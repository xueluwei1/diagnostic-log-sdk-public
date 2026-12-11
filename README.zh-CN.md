# 诊断日志 SDK

[English](README.md)

Android 诊断日志上传库及 Gradle 插件。公开 SDK 不包含个人接收端 CA、加密接收配置、签名密钥或令牌；每个 App 在自己的私有仓库提供接收端配置。

## 模块

JitPack 在 `com.github.xueluwei1.diagnostic-log-sdk-public` 下发布：

- `gradle-plugin:v1.0.0`：插件 ID 为 `androidx.mtest.diagnostics`。
- `diagnostic-log-sdk:v1.0.0`：运行库，由插件在非 Bundle 构建时自动添加。

Kotlin、Java 包名仍为 `androidx.mtest.diagnostics`。宿主 App 需支持 Android API 26 及以上，并使用兼容的 Android Gradle Plugin。

## App 接入

在 App 的构建脚本和运行依赖两个仓库范围中配置 `https://jitpack.io`，可以统一写在 `settings.gradle`。公开包不需要 GitHub 或 JitPack 的 `credentials`；如果项目使用公司镜像，镜像需代理公开 JitPack 构件。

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

在 App 的 buildscript classpath 声明 `gradle-plugin` 模块，只在非 Bundle 构建时应用 `androidx.mtest.diagnostics`。插件 classpath、非 Bundle 源码和 Debug 入口必须使用一致的分包条件。App 的内部 Debug 页面调用生成的 `utils.diagnostics.DiagnosticLogUploader`，并提供既有 FbLogger/FileEncryption 实现和临时加密日志文件。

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

App 的私有仓库提供：

- `diagnostics/receiver-ca.pem`：接收服务的 CA 公钥证书。
- `diagnostics/receiver-config.enc`：使用该 App Release 签名证书加密的接收配置。

可通过 Gradle 属性 `diagnosticCaFile` 和 `diagnosticEnvelopeFile` 修改路径。不要提交 CA 私钥、签名私钥或明文接收令牌。非 Bundle 云端 Release 必须具有匹配的签名私钥和加密配置，缺失时构建会明确失败；本地构建默认读取 App 提供的 CA 和电脑上的接收服务身份。

如需从 App 自己的私有 `DiagnosticReceiver.properties` 生成加密配置，执行 `encryptDiagnosticReceiverConfig` 并传入 `-PdiagnosticRecipientCertificate=/签名公钥证书路径`；也可以用 `-PdiagnosticLocalConfig=/明文配置路径` 指定明文输入。

Google Play Bundle 不应包含诊断运行库、生成的上传代码、非 Bundle 源码或诊断 CA。应核对 App 实际的 Bundle 分流条件和运行时依赖；公开插件包本身不会携带接收端配置。

可选的本机接收服务见 [receiver/README.md](receiver/README.md)。
