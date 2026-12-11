package androidx.mtest.diagnostics

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.nio.file.Files
import java.security.MessageDigest

class ReceiptTest {
    @Test fun validatesDigestOfExactUploadedFile() {
        val file = Files.createTempFile("receipt", ".log").toFile()
        try {
            file.writeText("encrypted contents")
            val digest = MessageDigest.getInstance("SHA-256").digest(file.readBytes()).joinToString("") { "%02x".format(it.toInt() and 0xff) }
            assertEquals("BUG-42/log", DiagnosticUploadReceipt.verify("BUG-42/log\nsha256=$digest\n", file))
            file.appendText("tamper")
            assertThrows(IllegalArgumentException::class.java) { DiagnosticUploadReceipt.verify("BUG-42/log\nsha256=$digest\n", file) }
        } finally { file.delete() }
    }
    @Test fun rejectsMissingOrMalformedDigest() {
        val file = Files.createTempFile("receipt", ".log").toFile()
        try {
            assertThrows(IllegalArgumentException::class.java) { DiagnosticUploadReceipt.verify("BUG-42/log\nsha256=wrong", file) }
            assertThrows(IllegalArgumentException::class.java) { DiagnosticUploadReceipt.verify("", file) }
        } finally { file.delete() }
    }
}
