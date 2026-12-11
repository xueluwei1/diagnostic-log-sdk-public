package androidx.mtest.diagnostics

import java.io.File
import java.security.MessageDigest

/** Confirms that the receiver stored the exact encrypted request body. */
internal object DiagnosticUploadReceipt {
    fun verify(body: String, encrypted: File): String {
        val lines = body.lineSequence().toList()
        val receipt = lines.firstOrNull().orEmpty()
        require(receipt.isNotBlank()) { "发送结果未确认，请先检查电脑收件记录" }
        val receivedDigest = lines.firstOrNull { it.startsWith("sha256=") }?.removePrefix("sha256=")
        require(receivedDigest != null && receivedDigest.matches(Regex("[0-9a-f]{64}"))) { "接收端未返回有效的文件校验值，请检查电脑收件记录" }
        val digest = MessageDigest.getInstance("SHA-256")
        encrypted.inputStream().buffered().use { input ->
            val buffer = ByteArray(8192)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        val localDigest = digest.digest().joinToString("") { "%02x".format(it.toInt() and 0xff) }
        require(MessageDigest.isEqual(localDigest.toByteArray(Charsets.US_ASCII), receivedDigest.toByteArray(Charsets.US_ASCII))) {
            "接收端文件校验失败，请检查电脑收件记录"
        }
        return receipt
    }
}
