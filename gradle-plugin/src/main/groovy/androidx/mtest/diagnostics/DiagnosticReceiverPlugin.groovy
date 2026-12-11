package androidx.mtest.diagnostics

import org.gradle.api.Plugin
import org.gradle.api.Project

/** Configures diagnostics for internal builds only. */
class DiagnosticReceiverPlugin implements Plugin<Project> {
    @Override
    void apply(Project project) {
        project.pluginManager.withPlugin('com.android.application') {
            if (!project.rootProject.file('bundle.txt').exists()) {
                project.dependencies.add('implementation', getClass().getResource('/diagnostic-sdk-coordinate.txt').getText('UTF-8').trim())
                project.extensions.extraProperties.set('sharedDiagnosticUploader', getClass().getResource('/DiagnosticLogUploader.kt.txt').getText('UTF-8'))
                project.apply(from: getClass().getResource('/diagnostics.gradle'))
            }
        }
    }
}
