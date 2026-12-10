plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "uz.mudir.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "uz.mudir.app"
        minSdk = 26
        targetSdk = 34
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
    }

    // Doimiy imzo: yangilanish eski ilova ustidan o'rnatiladi (o'chirib qayta o'rnatish shart emas).
    // MUDIR_KEYSTORE_B64 GitHub sirida bo'lsa — o'sha, bo'lmasa repodagi kalit ishlatiladi.
    signingConfigs {
        create("mudir") {
            storeFile = file(System.getenv("MUDIR_KEYSTORE") ?: "mudir.keystore")
            storePassword = System.getenv("MUDIR_KEYSTORE_PASS") ?: "mudir-ilova-2026"
            keyAlias = "mudir"
            keyPassword = System.getenv("MUDIR_KEYSTORE_PASS") ?: "mudir-ilova-2026"
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("mudir")
        }
        debug { signingConfig = signingConfigs.getByName("mudir") }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
}
