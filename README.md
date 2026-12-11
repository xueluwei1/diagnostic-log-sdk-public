# Diagnostic Log SDK

[中文说明](README.zh-CN.md)

An Android diagnostic uploader and Gradle plugin. The SDK contains no personal receiver CA, encrypted receiver configuration, signing key or token. Each app supplies its own receiver inputs in its private repository.

## Modules

JitPack publishes these modules under `com.github.xueluwei1.diagnostic-log-sdk-public`:

- `gradle-plugin:v1.0.1`: plugin ID `androidx.mtest.diagnostics`.
- `diagnostic-log-sdk:v1.0.1`: runtime library, added by the plugin to non-Bundle builds.

Kotlin and Java package names remain `androidx.mtest.diagnostics`. The host app needs Android API 26+ and a compatible Android Gradle Plugin.

## App integration

Add `https://jitpack.io` to the root buildscript and app runtime repository scopes. These can be configured centrally in `settings.gradle`; they do not require GitHub or JitPack credentials for this public package. Existing company mirrors must proxy public JitPack artifacts.

```groovy
// settings.gradle: plugin classpath and App runtime have separate repository scopes.
def addDiagnosticRepository = { repos ->
    repos.maven {
        name = 'DiagnosticJitPack'
        url = uri('https://jitpack.io')
        content { includeGroup 'com.github.xueluwei1.diagnostic-log-sdk-public' }
    }
}
gradle.beforeProject { target ->
    if (target.path == ':') {
        addDiagnosticRepository(target.buildscript.repositories)
    } else if (target.path == ':app') {
        addDiagnosticRepository(target.repositories)
    }
}
```

Declare the plugin's `gradle-plugin` module on the root buildscript classpath and conditionally apply `androidx.mtest.diagnostics` only to non-Bundle builds. Make the same Bundle decision for the plugin classpath, non-Bundle source sets and Debug entry. The host app calls its generated `utils.diagnostics.DiagnosticLogUploader` from its internal Debug screen. It supplies its existing FbLogger/FileEncryption implementation and a temporary encrypted log file.

```groovy
// Root build.gradle: add to the existing buildscript dependencies block.
buildscript {
    dependencies {
        if (!rootProject.file('bundle.txt').exists()) {
            classpath 'com.github.xueluwei1.diagnostic-log-sdk-public:gradle-plugin:v1.0.1'
        }
    }
}
// app/build.gradle: after the plugins block.
if (!isBundleFileExist) { apply plugin: 'androidx.mtest.diagnostics' }
```

The app's private repository supplies:

- `diagnostics/receiver-ca.pem`: the receiver's public CA certificate.
- `diagnostics/receiver-config.enc`: receiver configuration produced using a key derived from the app applicationId and a random IV, independent of the app signing key.

On first integration, copy the local receiver CA to the app and run `./gradlew :app:prepareDiagnosticReceiverConfig`. The task reads the local receiver identity and token and generates the app configuration without any signing input. Override paths with `diagnosticCaFile`, `diagnosticEnvelopeFile` or `diagnosticLocalConfig`. Cloud non-Bundle Release uses the app-owned configuration and fails when it is absent or belongs to another applicationId.

An applicationId is public, so its derived key provides obfuscation, not confidentiality. Never commit the CA private key, signing private key or plaintext receiver token. Uploaded log files remain encrypted by the host app's `FileEncryption` and travel over HTTPS; this is independent of receiver configuration obfuscation.

A Google Play Bundle must not include the diagnostic plugin's runtime SDK, generated uploader, non-Bundle sources or diagnostic CA. Verify the app's actual Bundle build conditions and runtime dependency graph. The public plugin itself never packages the receiver inputs into its own artifact.

See [receiver setup](receiver/README.md) for the optional local service.
