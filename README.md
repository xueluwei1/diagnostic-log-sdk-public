# Diagnostic Log SDK

Android diagnostic log uploader and Gradle integration plugin. The public library and plugin contain no receiver identity, CA certificate or encrypted receiver configuration.

## JitPack modules

The JitPack repository publishes `com.github.xueluwei1.diagnostic-log-sdk-public:gradle-plugin:<version>` and `com.github.xueluwei1.diagnostic-log-sdk-public:diagnostic-log-sdk:<version>`. Apply plugin ID `androidx.mtest.diagnostics` to internal builds only; it adds the matching SDK module. Java/Kotlin package names remain `androidx.mtest.diagnostics`.

## Application-owned receiver inputs

Each private app supplies `diagnostics/receiver-ca.pem` and `diagnostics/receiver-config.enc` at its root. The first is the receiver CA public certificate. The second is the encrypted receiver configuration, sealed to the app release signing certificate; cloud non-Bundle release builds decrypt it using the existing signing key. Paths may be overridden with Gradle properties `diagnosticCaFile` and `diagnosticEnvelopeFile`. Never publish receiver inputs, signing private keys or plaintext tokens in a public repository.

Local non-Bundle builds use the app-supplied CA and the local receiver identity at `~/.diagnostic-log/diagnostic_receiver`. The plugin also accepts an optional private `DiagnosticReceiver.properties` override. Its `encryptDiagnosticReceiverConfig` task creates an encrypted configuration from that override with `-PdiagnosticRecipientCertificate=/path/to/release-cert.pem`.

The host app connects its Debug page to the generated uploader, and supplies `FbLogger`, `FileEncryption` and a temporary encrypted log. Bundle builds must exclude the plugin classpath, plugin and non-Bundle sources using the host app's build conditions. See `receiver/README.md` for the optional local service.
