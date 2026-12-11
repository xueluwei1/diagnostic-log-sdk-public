# 诊断日志 SDK

[English](README.md)

Android 诊断日志上传库及 Gradle 插件。公开 SDK 不包含个人接收端 CA、加密接收配置、签名密钥或令牌；每个 App 在自己的私有仓库提供接收端配置。

## 模块

JitPack 在 `com.github.xueluwei1.diagnostic-log-sdk-public` 下发布：

- `gradle-plugin:v1.0.1`：插件 ID 为 `androidx.mtest.diagnostics`。
- `diagnostic-log-sdk:v1.0.1`：运行库，由插件在非 Bundle 构建时自动添加。

Kotlin、Java 包名仍为 `androidx.mtest.diagnostics`。宿主 App 需支持 Android API 26 及以上，并使用兼容的 Android Gradle Plugin。

## App 接入

在根项目构建脚本和 App 运行依赖两个仓库范围中配置 `https://jitpack.io`，可以统一写在 `settings.gradle`。公开包不需要 GitHub 或 JitPack 的 `credentials`；如果项目使用公司镜像，镜像需代理公开 JitPack 构件。

```groovy
// settings.gradle：插件 classpath 与 App 运行时依赖分属两个仓库范围。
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

在根项目的 buildscript classpath 声明 `gradle-plugin` 模块，只在非 Bundle 构建时应用 `androidx.mtest.diagnostics`。插件 classpath、非 Bundle 源码和 Debug 入口必须使用一致的分包条件。App 的内部 Debug 页面调用生成的 `utils.diagnostics.DiagnosticLogUploader`，并提供既有 FbLogger/FileEncryption 实现和临时加密日志文件。

```groovy
// 根 build.gradle：添加到已有的 buildscript dependencies 块。
buildscript {
    dependencies {
        if (!rootProject.file('bundle.txt').exists()) {
            classpath 'com.github.xueluwei1.diagnostic-log-sdk-public:gradle-plugin:v1.0.1'
        }
    }
}
// app/build.gradle：在 plugins 块之后应用。
if (!isBundleFileExist) { apply plugin: 'androidx.mtest.diagnostics' }
```

App 的私有仓库提供：

- `diagnostics/receiver-ca.pem`：接收服务的 CA 公钥证书。
- `diagnostics/receiver-config.enc`：由 App 包名派生密钥并使用随机 IV 生成的接收配置，与 App 签名无关。

首次接入时，将本机接收服务的 CA 公钥证书放入上述路径，然后执行 `./gradlew :app:prepareDiagnosticReceiverConfig`；任务自动读取本机接收服务身份及令牌，生成该 App 的配置，不需要填写签名信息。也可以通过 `diagnosticCaFile`、`diagnosticEnvelopeFile` 和 `diagnosticLocalConfig` 指定输入输出路径。云端非 Bundle Release 读取 App 自己的配置；包名不匹配或配置缺失时会失败。

包名是公开信息，这种派生只用于内网配置混淆，不提供机密性。不要提交 CA 私钥、签名私钥或明文接收令牌；发送的日志文件仍由 App 的 `FileEncryption` 加密并经 HTTPS 传输，与接收配置的混淆处理无关。

Google Play Bundle 不应包含诊断运行库、生成的上传代码、非 Bundle 源码或诊断 CA。应核对 App 实际的 Bundle 分流条件和运行时依赖；公开插件包本身不会携带接收端配置。

可选的本机接收服务见 [receiver/README.md](receiver/README.md)。
