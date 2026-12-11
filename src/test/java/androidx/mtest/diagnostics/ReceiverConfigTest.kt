package androidx.mtest.diagnostics

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ReceiverConfigTest {
    private val id = "a".repeat(32)
    private val token = "x".repeat(40)
    private fun config(url: String = "https://diag-$id.local", receiverId: String = id,
                       token: String = this.token, appId: String = "example-app") =
        ReceiverConfig(url, receiverId, token, "_diagnosticlog._tcp.", appId)

    @Test fun acceptsOnlyMatchingHttpsIdentityAndSafeCredentials() {
        assertTrue(config().valid())
        assertTrue(config(appId = "com.example.app").valid())
        assertFalse(config(url = "http://diag-$id.local").valid())
        assertFalse(config(url = "https://other.local").valid())
        assertFalse(config(receiverId = "bad").valid())
        assertFalse(config(token = "short").valid())
        assertFalse(config(appId = "a\nb").valid())
    }
    @Test fun defaultToStringDoesNotDiscloseToken() {
        assertFalse(config().toString().contains(token))
    }
}
