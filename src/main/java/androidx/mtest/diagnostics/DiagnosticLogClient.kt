package androidx.mtest.diagnostics

import android.content.Context
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.Proxy
import java.net.URL
import java.net.UnknownHostException
import java.security.KeyStore
import java.security.cert.CertificateFactory
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.Dns
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.Response

/** Application-supplied receiver identity; do not put credentials in library source. */
class ReceiverConfig(
    val url: String,
    val receiverId: String,
    val token: String,
    val serviceType: String,
    val appId: String,
    val caAssetName: String = "diagnostic_receiver_ca.pem"
) {
    val configured: Boolean get() = url.isNotBlank() && token.isNotBlank() && receiverId.isNotBlank() && serviceType.isNotBlank() && appId.isNotBlank()
    internal fun valid(): Boolean = receiverId.matches(Regex("[0-9a-f]{32}")) &&
        url == "https://diag-$receiverId.local" && token.matches(Regex("[A-Za-z0-9_-]{32,128}")) &&
        serviceType.startsWith("_") && serviceType.endsWith("._tcp.") &&
        appId.matches(Regex("[A-Za-z0-9_.-]{1,64}")) && caAssetName.isNotBlank() && !caAssetName.contains("..")
}

/**
 * LAN discovery, authenticated HTTPS upload and receipt integrity verification.
 * Call upload on an IO dispatcher. [createEncryptedLog] must return an owned temporary
 * encrypted file; the library deletes it after upload, including on cancellation or failure.
 * Callbacks must not include secrets in log messages.
 */
object DiagnosticLogClient {
    suspend fun upload(
        context: Context,
        config: ReceiverConfig,
        bugIds: List<String>,
        createEncryptedLog: () -> File,
        log: (String) -> Unit = {}
    ): String {
        check(config.configured) { "本机接收端尚未配置" }
        require(config.valid()) { "接收机身份配置无效" }
        require(bugIds.isNotEmpty() && bugIds.size <= 10 && bugIds.distinct().size == bugIds.size &&
            bugIds.all { Regex("BUG-[0-9]{1,8}").matches(it) }) { "BUG 编号无效" }
        fun trace(message: String) { runCatching { log(message) } }
        trace("diagnostic_upload action=discovery_started")
        val endpoint = DiagnosticReceiverDiscovery.find(context.applicationContext, config)
        val host = URL(config.url).host
        require(host == "diag-${config.receiverId}.local") { "接收机身份配置无效" }
        val trust = trustManager(context, config.caAssetName)
        val tls = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
        val client = OkHttpClient.Builder()
            .socketFactory(endpoint.network.socketFactory)
            .dns(object : Dns {
                override fun lookup(hostname: String): List<InetAddress> {
                    if (hostname != host) throw UnknownHostException("仅允许已配置的局域网接收机")
                    return listOf(endpoint.address)
                }
            })
            .sslSocketFactory(tls.socketFactory, trust)
            .proxy(Proxy.NO_PROXY)
            .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
            .connectTimeout(10, TimeUnit.SECONDS).readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS).callTimeout(40, TimeUnit.SECONDS).build()
        var export: File? = null
        try {
            val base = "https://$host:${endpoint.port}"
            client.newCall(Request.Builder().url("$base/health").header("Connection", "close").build()).await().use { response ->
                check(response.code == 200 && response.header("X-Diagnostic-Receiver") == config.receiverId) { "接收机身份检查失败" }
            }
            trace("diagnostic_upload action=receiver_verified")
            val file = createEncryptedLog()
            export = file
            require(file.isFile && file.length() in 1..20L * 1024 * 1024) { "诊断日志为空或超过接收端 20 MB 限制" }
            val request = Request.Builder().url("$base/api/logs")
                .header("X-Upload-Token", config.token).header("X-Bug-Ids", bugIds.joinToString(","))
                .header("X-App-Package", context.packageName)
                .post(file.asRequestBody("application/octet-stream".toMediaType())).build()
            trace("diagnostic_upload action=upload_started bytes=${file.length()}")
            val response = try { client.newCall(request).await() }
                catch (error: IOException) { throw IOException("发送结果未确认，请先检查电脑收件记录", error) }
            return response.use {
                check(response.code == HttpURLConnection.HTTP_CREATED) { "接收端返回 HTTP ${response.code}" }
                val receipt = try { response.body?.string().orEmpty() }
                    catch (error: IOException) { throw IOException("发送结果未确认，请先检查电脑收件记录", error) }
                DiagnosticUploadReceipt.verify(receipt, file).also { trace("diagnostic_upload action=succeeded integrity=sha256") }
            }
        } finally {
            export?.delete()
            client.connectionPool.evictAll()
            client.dispatcher.executorService.shutdown()
        }
    }

    @OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
    private suspend fun Call.await(): Response = suspendCancellableCoroutine { continuation ->
        continuation.invokeOnCancellation { cancel() }
        enqueue(object : Callback {
            override fun onFailure(call: Call, error: IOException) { if (continuation.isActive) continuation.resumeWithException(error) }
            override fun onResponse(call: Call, response: Response) { continuation.resume(response) { response.close() } }
        })
    }

    private fun trustManager(context: Context, assetName: String): X509TrustManager {
        val certificate = context.assets.open(assetName).use { CertificateFactory.getInstance("X.509").generateCertificate(it) }
        val keyStore = KeyStore.getInstance(KeyStore.getDefaultType()).apply { load(null); setCertificateEntry("diagnostic-receiver", certificate) }
        val factory = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(keyStore) }
        return factory.trustManagers.filterIsInstance<X509TrustManager>().single()
    }
}
