#!/usr/bin/env python3
"""Soporte de Android TV para Xtra-Kick (versión 2).

Se ejecuta desde la raíz del repositorio, antes de compilar:
    python3 .github/tv_patch.py

Cambios:
  1. Archivo nuevo TvFocus.kt: resalta con un marco ámbar (y agranda un poco los
     elementos pequeños) lo que está seleccionado con el control remoto, en TODAS
     las pantallas de la actividad principal, incluidos reproductor y multiview.
  2. PlayerFragment: la primera tecla muestra los controles y las flechas mueven la
     selección entre botones; OK pulsa el botón seleccionado.
  3. MainActivity: envía las teclas del control al reproductor e instala el resaltado.
Solo se activa en dispositivos de TV. Si un ancla no se encuentra, falla con mensaje claro.
"""
import sys
from pathlib import Path

BASE = Path("app/src/main/java/com/xtrakick/app/ui")
PLAYER = BASE / "player" / "PlayerFragment.kt"
MAIN = BASE / "main" / "MainActivity.kt"
TVFOCUS = BASE / "common" / "TvFocus.kt"


def replace_once(text: str, anchor: str, new: str, label: str) -> str:
    count = text.count(anchor)
    if count != 1:
        sys.exit(f"ERROR [{label}]: el ancla aparece {count} veces (se esperaba 1).")
    return text.replace(anchor, new, 1)


# ---------------------------------------------------------------- TvFocus.kt (nuevo)
TVFOCUS_SRC = '''package com.xtrakick.app.ui.common

import android.app.Activity
import android.app.UiModeManager
import android.content.Context
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.LayerDrawable
import android.view.View
import androidx.recyclerview.widget.RecyclerView
import java.lang.ref.WeakReference

/** Resaltado visible del elemento seleccionado con el control remoto (Android TV). */
object TvFocus {
    private var lastView: WeakReference<View>? = null
    private var lastForeground: Drawable? = null
    private var lastScaleX = 1f
    private var lastScaleY = 1f

    fun isTelevision(context: Context): Boolean {
        val uiMode = context.getSystemService(Context.UI_MODE_SERVICE) as? UiModeManager
        val pm = context.packageManager
        return uiMode?.currentModeType == Configuration.UI_MODE_TYPE_TELEVISION ||
            pm.hasSystemFeature(PackageManager.FEATURE_LEANBACK) ||
            !pm.hasSystemFeature(PackageManager.FEATURE_TOUCHSCREEN)
    }

    fun install(activity: Activity) {
        if (!isTelevision(activity)) return
        val density = activity.resources.displayMetrics.density
        activity.window.decorView.viewTreeObserver.addOnGlobalFocusChangeListener { _, newFocus ->
            clear()
            if (newFocus != null) {
                highlight(newFocus, density)
            }
        }
    }

    private fun highlight(view: View, density: Float) {
        if (view is RecyclerView) return
        val maxSide = (140 * density).toInt()
        val small = view.width in 1..maxSide && view.height in 1..maxSide
        val old = view.foreground
        lastView = WeakReference(view)
        lastForeground = old
        lastScaleX = view.scaleX
        lastScaleY = view.scaleY
        val ring = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = 10f * density
            setColor(0x33FFFFFF)
            setStroke(maxOf(2, (3 * density).toInt()), 0xFFFFC107.toInt())
        }
        view.foreground = if (old != null) LayerDrawable(arrayOf<Drawable>(old, ring)) else ring
        if (small) {
            view.animate().scaleX(lastScaleX * 1.15f).scaleY(lastScaleY * 1.15f).setDuration(100L).start()
        }
    }

    private fun clear() {
        val view = lastView?.get() ?: return
        lastView = null
        view.foreground = lastForeground
        view.animate().cancel()
        view.animate().scaleX(lastScaleX).scaleY(lastScaleY).setDuration(100L).start()
    }
}
'''

if TVFOCUS.exists() and "object TvFocus" in TVFOCUS.read_text(encoding="utf-8"):
    TVFOCUS.write_text(TVFOCUS_SRC, encoding="utf-8")
    print("TvFocus.kt actualizado.")
else:
    TVFOCUS.write_text(TVFOCUS_SRC, encoding="utf-8")
    print("TvFocus.kt creado.")

# ---------------------------------------------------------------- PlayerFragment
src = PLAYER.read_text(encoding="utf-8")
if "handleRemoteKey" in src:
    print("PlayerFragment ya tiene el parche; se omite.")
else:
    src = replace_once(
        src,
        "import android.view.Display\n",
        "import android.view.Display\nimport android.view.FocusFinder\nimport android.view.KeyEvent\n",
        "imports",
    )
    src = replace_once(
        src,
        "        eagerLoadStream()\n        with(binding) {",
        "        eagerLoadStream()\n        setupRemoteFocus()\n        with(binding) {",
        "onViewCreated",
    )

    remote_block = '''    // ---- Soporte de control remoto (D-pad) para Android TV ----
    private var remoteKeyConsumedDown = false

    private fun isTelevisionDevice(): Boolean {
        val ctx = context ?: return false
        val uiMode = ctx.getSystemService(Context.UI_MODE_SERVICE) as? android.app.UiModeManager
        val pm = ctx.packageManager
        return uiMode?.currentModeType == Configuration.UI_MODE_TYPE_TELEVISION ||
            pm.hasSystemFeature(PackageManager.FEATURE_LEANBACK) ||
            !pm.hasSystemFeature(PackageManager.FEATURE_TOUCHSCREEN)
    }

    /** Hace enfocables los botones de los controles (el resaltado lo dibuja TvFocus). */
    private fun setupRemoteFocus() {
        val b = _binding ?: return
        if (!isTelevisionDevice()) return
        fun prepareFocus(v: View) {
            if (v is ViewGroup) {
                for (i in 0 until v.childCount) {
                    prepareFocus(v.getChildAt(i))
                }
            }
            if (v is TimeBar || v is android.widget.ImageButton || v is android.widget.Button || v.isClickable) {
                v.isFocusable = true
                v.isFocusableInTouchMode = true
            }
        }
        prepareFocus(b.playerControls.root)
    }

    /**
     * Teclas del control remoto. Lo llama MainActivity antes de la entrega normal.
     * Devuelve true si la tecla fue consumida.
     */
    fun handleRemoteKey(event: KeyEvent): Boolean {
        val b = _binding ?: return false
        if (!isMaximized || !isVisible || !isTelevisionDevice()) return false
        val code = event.keyCode
        val isDirection = code == KeyEvent.KEYCODE_DPAD_UP ||
            code == KeyEvent.KEYCODE_DPAD_DOWN ||
            code == KeyEvent.KEYCODE_DPAD_LEFT ||
            code == KeyEvent.KEYCODE_DPAD_RIGHT
        val isSelect = code == KeyEvent.KEYCODE_DPAD_CENTER ||
            code == KeyEvent.KEYCODE_ENTER ||
            code == KeyEvent.KEYCODE_NUMPAD_ENTER
        if (!isDirection && !isSelect) return false
        if (event.action == KeyEvent.ACTION_UP) {
            if (remoteKeyConsumedDown) {
                remoteKeyConsumedDown = false
                return true
            }
            return false
        }
        if (event.action != KeyEvent.ACTION_DOWN) return false
        if (b.offlineOverlay.isVisible) return false

        val controls: ViewGroup = b.playerControls.root
        if (!controls.isVisible) {
            showController(force = true)
            if (!b.playerControls.playPause.requestFocus()) {
                controls.requestFocus()
            }
            remoteKeyConsumedDown = true
            return true
        }

        rescheduleHideController()
        val focused = controls.findFocus()
        if (focused == null) {
            if (!b.playerControls.playPause.requestFocus()) {
                controls.requestFocus()
            }
            remoteKeyConsumedDown = true
            return true
        }
        if (isSelect) {
            return false
        }
        if (focused is TimeBar &&
            (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT)
        ) {
            return false
        }
        val direction = when (code) {
            KeyEvent.KEYCODE_DPAD_UP -> View.FOCUS_UP
            KeyEvent.KEYCODE_DPAD_DOWN -> View.FOCUS_DOWN
            KeyEvent.KEYCODE_DPAD_LEFT -> View.FOCUS_LEFT
            else -> View.FOCUS_RIGHT
        }
        val next = FocusFinder.getInstance().findNextFocus(controls, focused, direction)
        next?.requestFocus(direction)
        remoteKeyConsumedDown = true
        return true
    }

'''
    src = replace_once(
        src,
        "    protected fun rescheduleHideController() {",
        remote_block + "    protected fun rescheduleHideController() {",
        "handleRemoteKey",
    )
    PLAYER.write_text(src, encoding="utf-8")
    print("PlayerFragment parcheado.")

# ---------------------------------------------------------------- MainActivity
main = MAIN.read_text(encoding="utf-8")
if "handleRemoteKey" in main:
    print("MainActivity ya tiene el parche; se omite.")
else:
    main = replace_once(
        main,
        "import android.view.Menu\n",
        "import android.view.KeyEvent\nimport android.view.Menu\n",
        "main imports",
    )
    main = replace_once(
        main,
        "import com.xtrakick.app.ui.player.IvsPlayerFragment\n",
        "import com.xtrakick.app.ui.common.TvFocus\nimport com.xtrakick.app.ui.player.IvsPlayerFragment\n",
        "main tvfocus import",
    )
    main = replace_once(
        main,
        "    override fun onCreate(savedInstanceState: Bundle?) {",
        '''    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (playerFragment?.handleRemoteKey(event) == true) {
            return true
        }
        return super.dispatchKeyEvent(event)
    }

    override fun onPostCreate(savedInstanceState: Bundle?) {
        super.onPostCreate(savedInstanceState)
        TvFocus.install(this)
    }

    override fun onCreate(savedInstanceState: Bundle?) {''',
        "main dispatchKeyEvent",
    )
    MAIN.write_text(main, encoding="utf-8")
    print("MainActivity parcheado.")

# ---------------------------------------------------------------- GridRecyclerView
GRID = BASE / "view" / "GridRecyclerView.kt"
grid = GRID.read_text(encoding="utf-8")
if "TvFocus.isTelevision" in grid:
    print("GridRecyclerView ya tiene el parche; se omite.")
else:
    grid = replace_once(
        grid,
        'private val landscapeColumns = prefs.getString(AppConstants.LANDSCAPE_COLUMN_COUNT, "2")!!.toInt()',
        'private val landscapeColumns = prefs.getString(AppConstants.LANDSCAPE_COLUMN_COUNT, "2")!!.toInt().let {\n'
        '        if (com.xtrakick.app.ui.common.TvFocus.isTelevision(context)) maxOf(it, 4) else it\n'
        '    }',
        "grid columns",
    )
    GRID.write_text(grid, encoding="utf-8")
    print("GridRecyclerView parcheado (mínimo 4 columnas en TV).")

print("Listo.")
