package com.golden.ytdown

import android.app.Activity
import android.content.Intent
import android.content.pm.ActivityInfo
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.WindowManager
import android.widget.Toast
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.VideoSize
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.PlayerView

// 另一個播放器（Media3 ExoPlayer）：App 內建網頁播放器播不了的格式（HEVC／H.265、MPEG-4 Part 2、MOV、AC3 等聲音）改用這個。
// 用手機本身的硬體解碼器，聲音另外有 FFmpeg 軟體解碼備援（跟 MX Player 的做法類似）。還是不行就交給其他 App。
class PlayerActivity : Activity() {
    private var player: ExoPlayer? = null
    private var uri: Uri? = null

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        uri = intent.data ?: run { finish(); return }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.decorView.setBackgroundColor(Color.BLACK)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowInsetsControllerCompat(window, window.decorView).apply {
            hide(WindowInsetsCompat.Type.systemBars())
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        }
        val rf = DefaultRenderersFactory(this)
            .setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON)   // 手機解不了的聲音格式改用 FFmpeg
            .setEnableDecoderFallback(true)                                                   // 第一個解碼器失敗就換下一個
        val p = ExoPlayer.Builder(this, rf).build()
        player = p
        val v = PlayerView(this).apply {
            setBackgroundColor(Color.BLACK)
            this.player = p
            keepScreenOn = true
            setShowNextButton(false); setShowPreviousButton(false)
            controllerShowTimeoutMs = 2500
        }
        setContentView(v)
        p.addListener(object : Player.Listener {
            override fun onVideoSizeChanged(s: VideoSize) {
                if (s.width <= 0 || s.height <= 0) return
                val w = s.width * s.pixelWidthHeightRatio
                requestedOrientation = if (w > s.height) ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE else ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
            }
            override fun onPlayerError(e: PlaybackException) {
                Toast.makeText(this@PlayerActivity, "這個播放器也播不了，改用其他 App 開", Toast.LENGTH_LONG).show()
                try {
                    val i = Intent(Intent.ACTION_VIEW).setDataAndType(uri, contentResolver.getType(uri!!) ?: "video/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    startActivity(Intent.createChooser(i, "用什麼打開"))
                } catch (_: Exception) {}
                finish()
            }
        })
        p.setMediaItem(MediaItem.fromUri(uri!!))
        p.seekTo(intent.getLongExtra("pos", 0L))
        p.prepare(); p.playWhenReady = true
    }

    override fun onPause() { super.onPause(); player?.pause() }
    override fun onDestroy() { player?.release(); player = null; super.onDestroy() }
}
