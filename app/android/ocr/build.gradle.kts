// The strip reader, as plain Kotlin on the JVM so it is tested on a PC against the
// same models the PC reader uses. On the phone, ONNX Runtime for Android provides the
// same `ai.onnxruntime` API at run time (the app depends on it).
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.kotlin.jvm)
}

java {
    sourceCompatibility = JavaVersion.VERSION_11
    targetCompatibility = JavaVersion.VERSION_11
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_11)
    }
}

dependencies {
    compileOnly(libs.onnxruntime.jvm)
    testImplementation(libs.onnxruntime.jvm)
    testImplementation(libs.junit)
}

// ONNX Runtime's Windows DLL needs the VC++ 14.40+ runtime, but some desktop JDKs (Android
// Studio's JBR among them) bundle an older msvcp140.dll next to java.exe; the JVM loads it at
// start-up and onnxruntime.dll then crashes inside it. On such a JDK the tests run on a copy of
// it in build/ whose bundled VC++ runtime DLLs are swapped for the system's newer ones (they are
// backward compatible). Test-only: on a phone, onnxruntime-android has no MSVC runtime at all.
val vcRuntimeDlls = listOf("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
val hostJavaHome = File(System.getProperty("java.home"))
val systemDllDir = File(System.getenv("SystemRoot") ?: "C:\\Windows", "System32")

/** FileVersion of a Windows DLL (from its VS_FIXEDFILEINFO), -1 when absent. */
fun dllVersion(file: File): Long {
    if (!file.isFile) return -1
    val b = file.readBytes()
    fun le32(o: Int): Long = (0 until 4).fold(0L) { v, k -> v or ((b[o + k].toLong() and 0xFF) shl (8 * k)) }
    for (i in 0 until b.size - 16) {
        if (le32(i) == 0xFEEF04BDL) return (le32(i + 8) shl 32) or le32(i + 12)
    }
    return -1
}

val swapVcRuntime = System.getProperty("os.name").startsWith("Windows") &&
    dllVersion(File(hostJavaHome, "bin/msvcp140.dll")) in 0 until dllVersion(File(systemDllDir, "msvcp140.dll"))
val testJvmHome = layout.buildDirectory.dir("test-jvm")
val prepareTestJvm = tasks.register<Sync>("prepareTestJvm") {
    from(hostJavaHome) { exclude(vcRuntimeDlls.map { "bin/$it" }) }
    from(vcRuntimeDlls.map { File(systemDllDir, it) }.filter { it.isFile }) { into("bin") }
    into(testJvmHome)
}

tasks.test {
    if (swapVcRuntime) {
        dependsOn(prepareTestJvm)
        executable = testJvmHome.get().file("bin/java.exe").asFile.absolutePath
    }
    // the models live in the app's assets; tests read them from there
    systemProperty("rx.models", rootProject.file("app/src/main/assets/models").absolutePath)
    maxHeapSize = "2g"
    testLogging {
        events("passed", "failed", "skipped")
        showStandardStreams = true
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
    }
}
