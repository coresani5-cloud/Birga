plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "uz.hamroh.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "uz.hamroh.app"
        minSdk = 26
        targetSdk = 34
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
    }

    // Doimiy imzo: yangilanish eski ilova ustidan o'rnatiladi (o'chirib qayta o'rnatish shart emas).
    // HAMROH_KEYSTORE_B64 GitHub sirida bo'lsa — o'sha, bo'lmasa repodagi kalit ishlatiladi.
    signingConfigs {
        create("hamroh") {
            storeFile = file(System.getenv("HAMROH_KEYSTORE") ?: "hamroh.keystore")
            storePassword = System.getenv("HAMROH_KEYSTORE_PASS") ?: "hamroh2026"
            keyAlias = "hamroh"
            keyPassword = System.getenv("HAMROH_KEYSTORE_PASS") ?: "hamroh2026"
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("hamroh")
        }
        debug { signingConfig = signingConfigs.getByName("hamroh") }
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
