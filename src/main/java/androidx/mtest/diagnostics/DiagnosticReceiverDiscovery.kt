package androidx.mtest.diagnostics

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import java.net.Inet4Address
import java.net.InetAddress
import java.util.concurrent.Executor
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull

/** Discover for one upload only. Never keep an IP cache or use the cellular network. */
internal object DiagnosticReceiverDiscovery {
    data class Endpoint(val network: Network, val address: InetAddress, val port: Int)

    suspend fun find(context: Context, config: ReceiverConfig): Endpoint {
        val cm = context.getSystemService(ConnectivityManager::class.java)
        val wifi = cm.allNetworks.firstOrNull { network ->
            cm.getNetworkCapabilities(network)?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true &&
                cm.getNetworkCapabilities(network)?.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN) == true
        } ?: error("请将手机与接收电脑连接到同一 Wi-Fi")
        val manager = context.getSystemService(NsdManager::class.java)
        val wifiManager = context.applicationContext.getSystemService(WifiManager::class.java)
        val multicast = wifiManager.createMulticastLock("diagnostic-discovery").apply {
            setReferenceCounted(false)
            acquire()
        }
        val services = Channel<NsdServiceInfo>(32)
        val finished = AtomicBoolean(false)
        val listener = object : NsdManager.DiscoveryListener {
            override fun onDiscoveryStarted(type: String) {
                if (finished.get()) runCatching { manager.stopServiceDiscovery(this) }
            }
            override fun onDiscoveryStopped(type: String) = Unit
            override fun onServiceLost(info: NsdServiceInfo) = Unit
            override fun onServiceFound(info: NsdServiceInfo) {
                if (info.serviceType.trimEnd('.') == config.serviceType.trimEnd('.')) services.trySend(info)
            }
            override fun onStartDiscoveryFailed(type: String, code: Int) {
                services.close(IllegalStateException("局域网发现启动失败（$code），请检查 Wi-Fi 权限"))
            }
            override fun onStopDiscoveryFailed(type: String, code: Int) = Unit
        }
        try {

            if (Build.VERSION.SDK_INT >= 33) {
                manager.discoverServices(config.serviceType, NsdManager.PROTOCOL_DNS_SD,
                    wifi, Executor { it.run() }, listener)
            } else {
                manager.discoverServices(config.serviceType, NsdManager.PROTOCOL_DNS_SD, listener)
            }
            val found = withTimeoutOrNull(12_000) {
                var endpoint: Endpoint? = null
                while (endpoint == null) {
                    val info = services.receive()
                    val resolved = withTimeoutOrNull(3_000) { resolve(manager, info) } ?: continue
                    if (resolved.attributes["receiver_id"]?.toString(Charsets.UTF_8) != config.receiverId ||
                        resolved.attributes["v"]?.toString(Charsets.UTF_8) != "1" ||
                        resolved.attributes["app"]?.toString(Charsets.UTF_8) != config.appId) continue
                    @Suppress("DEPRECATION")
                    val address = if (Build.VERSION.SDK_INT >= 34) {
                        resolved.hostAddresses.firstOrNull { it is Inet4Address }
                    } else resolved.host
                    if (address == null) continue
                    if (address !is Inet4Address || !address.isSiteLocalAddress || address.isLoopbackAddress || resolved.port !in 1024..65535) continue
                    // Require an on-link address of this Wi-Fi, not a private IP via VPN/default route.
                    if (cm.getLinkProperties(wifi)?.linkAddresses?.none { link ->
                        link.address is Inet4Address && sameSubnet(link.address.address, address.address, link.prefixLength)
                    } != false) continue
                    endpoint = Endpoint(wifi, address, resolved.port)
                }
                endpoint
            } ?: error("未找到已配置的接收电脑，请确认同 Wi-Fi、接收服务已启动且网络允许设备互通")

            return found
        } finally {
            finished.set(true)
            runCatching { manager.stopServiceDiscovery(listener) }
            services.close()
            if (multicast.isHeld) multicast.release()

        }
    }

    @Suppress("DEPRECATION")
    private suspend fun resolve(manager: NsdManager, info: NsdServiceInfo): NsdServiceInfo? =
        suspendCancellableCoroutine { continuation ->
            val listener = object : NsdManager.ResolveListener {
                override fun onResolveFailed(info: NsdServiceInfo, code: Int) {
                    if (continuation.isActive) continuation.resume(null)
                }
                override fun onServiceResolved(info: NsdServiceInfo) {
                    if (continuation.isActive) continuation.resume(info)
                }
            }
            continuation.invokeOnCancellation {
                if (Build.VERSION.SDK_INT >= 34) runCatching { manager.stopServiceResolution(listener) }
            }
            try {
                manager.resolveService(info, listener)
            } catch (error: Exception) {
                if (continuation.isActive) continuation.resumeWithException(error)
            }
        }

    internal fun sameSubnet(left: ByteArray, right: ByteArray, prefix: Int): Boolean {
        if (left.size != 4 || right.size != 4 || prefix !in 1..32) return false
        return (0 until prefix).all { bit ->
            val mask = 1 shl (7 - bit % 8)
            (left[bit / 8].toInt() and mask) == (right[bit / 8].toInt() and mask)
        }
    }
}
