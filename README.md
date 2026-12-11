# Diagnostic Log SDK

[中文说明](README.zh-CN.md)

An Android diagnostic uploader and Gradle plugin. The SDK contains no personal receiver CA, encrypted receiver configuration, signing key or token. Each app supplies its own receiver inputs in its private repository.

## Modules

JitPack publishes these modules under `com.github.xueluwei1.diagnostic-log-sdk-public`:

- `gradle-plugin:v1.0.0`: plugin ID `androidx.mtest.diagnostics`.
- `diagnostic-log-sdk:v1.0.0`: runtime library, added by the plugin to non-Bundle builds.

Kotlin and Java package names remain `androidx.mtest.diagnostics`. The host app needs Android API 26+ and a compatible Android Gradle Plugin.

## App integration

Add `https://jitpack.io` to both the app buildscript and runtime repository scopes. These can be configured centrally in `settings.gradle`; they do not require GitHub or JitPack credentials for this public package. Existing company mirrors must proxy public JitPack artifacts.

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
    if (target.path == ':app') {
        addDiagnosticRepository(target.buildscript.repositories)
        addDiagnosticRepository(target.repositories)
    }
}
```

Declare the plugin's `gradle-plugin` module on the app buildscript classpath and conditionally apply `androidx.mtest.diagnostics` only to non-Bundle builds. Make the same Bundle decision for the plugin classpath, non-Bundle source sets and Debug entry. The host app calls its generated `utils.diagnostics.DiagnosticLogUploader` from its internal Debug screen. It supplies its existing FbLogger/FileEncryption implementation and a temporary encrypted log file.

```groovy
// Root build.gradle: reuse the app's existing Bundle flag if it already has one.
allprojects {
    ext {
        bundleFile = rootProject.file('bundle.txt')
        isBundleFileExist = bundleFile.exists() || gradle.startParameter.taskNames.any {
            it.tokenize(':').last().toLowerCase(java.util.Locale.ROOT).startsWith('bundle')
        }
    }
}
```

```groovy
// app/build.gradle: keep the same Bundle condition before declaring the plugins block.
buildscript {
    dependencies {
        def bundleBuild = rootProject.file('bundle.txt').exists() || gradle.startParameter.taskNames.any {
            it.tokenize(':').last().toLowerCase(java.util.Locale.ROOT).startsWith('bundle')
        }
        if (!bundleBuild) {
            classpath 'com.github.xueluwei1.diagnostic-log-sdk-public:gradle-plugin:v1.0.0'
        }
    }
}
// After the existing plugins block and com.android.application:
if (!isBundleFileExist) { apply plugin: 'androidx.mtest.diagnostics' }
```

The app's private repository supplies:

- `diagnostics/receiver-ca.pem`: the receiver's public CA certificate.
- `diagnostics/receiver-config.enc`: receiver configuration encrypted for the app's release signing certificate.

Paths can be overridden with Gradle properties `diagnosticCaFile` and `diagnosticEnvelopeFile`. Do not commit the CA private key, signing private key or plaintext receiver token. A non-Bundle cloud Release requires a matching signing private key and encrypted configuration; a missing input fails clearly. Local builds use the app-supplied CA and local receiver identity by default. To create an encrypted configuration from an app-owned private `DiagnosticReceiver.properties`, run `encryptDiagnosticReceiverConfig` with `-PdiagnosticRecipientCertificate=/path/to/release-certificate.pem`; an alternate plaintext input can be passed as `-PdiagnosticLocalConfig=/path/to/config.properties`.

A Google Play Bundle must not include the diagnostic plugin's runtime SDK, generated uploader, non-Bundle sources or diagnostic CA. Verify the app's actual Bundle build conditions and runtime dependency graph. The public plugin itself never packages the receiver inputs into its own artifact.

See [receiver setup](receiver/README.md) for the optional local service.
