package com.golden.ytdown

import kotlinx.coroutines.CancellationException
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** 一般的網路讀取：可以帶標頭和登入資料（cookies 檔），給 IG 這類要自己打 API 的平台用。 */
object Net {
    const val UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"

    /** 把 cookies.txt（Netscape 格式）變成 "a=b; c=d" */
    fun cookieHeader(key: String): String = cookieMap(key).entries.joinToString("; ") { it.key + "=" + it.value }
    fun cookieMap(key: String): Map<String, String> {
        if (key.isEmpty()) return emptyMap()
        val f = Engine.cookieFile(key); if (!f.exists()) return emptyMap()
        val seen = LinkedHashMap<String, String>()
        f.readLines().forEach { raw ->
            val line = if (raw.startsWith("#HttpOnly_")) raw.removePrefix("#HttpOnly_") else raw
            if (line.isBlank() || line.startsWith("#")) return@forEach
            val p = line.split("\t"); if (p.size >= 7) seen[p[5]] = p[6]
        }
        return seen
    }

    private fun open(url: String, method: String, headers: JSONObject?, cookies: String, body: String?): HttpURLConnection {
        val c = URL(url).openConnection() as HttpURLConnection
        // IG 不自動跟轉址：IG 不認登入時會一直轉來轉去，跟著走一次就是問 IG 二十幾次（帳號會被鎖）
        val ig = c.url.host.let { it == "instagram.com" || it.endsWith(".instagram.com") }
        c.connectTimeout = 20000; c.readTimeout = 60000; c.instanceFollowRedirects = !ig
        c.requestMethod = method.ifEmpty { "GET" }
        c.setRequestProperty("User-Agent", UA)
        if (headers != null) { val it = headers.keys(); while (it.hasNext()) { val k = it.next(); c.setRequestProperty(k, headers.optString(k)) } }
        val ck = cookieHeader(cookies); if (ck.isNotEmpty()) c.setRequestProperty("Cookie", ck)
        if (ig) cookieMap(cookies)["csrftoken"]?.let { c.setRequestProperty("X-CSRFToken", it) }   // 跟網頁版一樣帶上
        if (!body.isNullOrEmpty()) { c.doOutput = true; c.outputStream.use { it.write(body.toByteArray()) } }
        return c
    }

    fun text(url: String, method: String, headers: JSONObject?, cookies: String, body: String?, max: Int): Pair<Int, String> {
        val c = open(url, method, headers, cookies, body)
        try {
            val code = c.responseCode
            if (code in 300..399) return code to ("REDIRECT " + (c.getHeaderField("Location") ?: ""))   // 沒跟轉址：告訴畫面轉去哪
            val st = if (code in 200..299) c.inputStream else c.errorStream
            val bytes = st?.use { s ->
                val o = ByteArrayOutputStream(); val buf = ByteArray(65536)
                while (true) { val n = s.read(buf); if (n < 0) break; o.write(buf, 0, n); if (o.size() > max) break }
                o.toByteArray()
            } ?: ByteArray(0)
            return code to String(bytes, Charsets.UTF_8)
        } finally { c.disconnect() }
    }

    /** 邊下載邊寫檔（不佔記憶體）。alive 回 false 就中斷。 */
    fun download(url: String, headers: JSONObject?, cookies: String, out: File, alive: () -> Boolean, onProg: (Long, Long) -> Unit) {
        val c = open(url, "GET", headers, cookies, null)
        try {
            val code = c.responseCode; if (code !in 200..299) throw Exception("HTTP $code")
            val total = c.contentLengthLong; var done = 0L
            c.inputStream.use { i -> out.outputStream().use { o ->
                val buf = ByteArray(1 shl 16)
                while (true) {
                    if (!alive()) throw CancellationException("已取消")
                    val n = i.read(buf); if (n < 0) break
                    o.write(buf, 0, n); done += n; onProg(done, total)
                }
            } }
        } finally { c.disconnect() }
    }
}
