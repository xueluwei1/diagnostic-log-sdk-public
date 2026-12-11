package androidx.mtest.diagnostics

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SubnetTest {
    @Test fun acceptsOnlyConfiguredIpv4Subnet() {
        val a = byteArrayOf(192.toByte(), 168.toByte(), 1, 3)
        val same = byteArrayOf(192.toByte(), 168.toByte(), 1, 99)
        val other = byteArrayOf(192.toByte(), 168.toByte(), 2, 1)
        assertTrue(DiagnosticReceiverDiscovery.sameSubnet(a, same, 24))
        assertFalse(DiagnosticReceiverDiscovery.sameSubnet(a, other, 24))
        assertFalse(DiagnosticReceiverDiscovery.sameSubnet(a, same, 0))
        assertFalse(DiagnosticReceiverDiscovery.sameSubnet(a, same, 33))
    }
}
