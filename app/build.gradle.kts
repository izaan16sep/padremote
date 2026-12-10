plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val releaseSigningEnvironment = mapOf(
    "PADREMOTE_KEYSTORE_PATH" to System.getenv("PADREMOTE_KEYSTORE_PATH"),
    "PADREMOTE_KEYSTORE_PASSWORD" to System.getenv("PADREMOTE_KEYSTORE_PASSWORD"),
    "PADREMOTE_KEY_ALIAS" to System.getenv("PADREMOTE_KEY_ALIAS"),
    "PADREMOTE_KEY_PASSWORD" to System.getenv("PADREMOTE_KEY_PASSWORD"),
)
val releaseBuildRequested = gradle.startParameter.taskNames.any {
    it.contains("release", ignoreCase = true)
}
if (releaseBuildRequested) {
    val missingSigningValues = releaseSigningEnvironment
        .filterValues { it.isNullOrBlank() }
        .keys
    if (missingSigningValues.isNotEmpty()) {
        throw GradleException(
            "A release APK must be signed. Set: ${missingSigningValues.joinToString()}."
        )
    }
}

android {
    namespace = "com.padremote.app"
    compileSdk = 35

    signingConfigs {
        create("release") {
            val keystorePath = releaseSigningEnvironment.getValue("PADREMOTE_KEYSTORE_PATH")
            if (!keystorePath.isNullOrBlank()) {
                storeFile = file(keystorePath)
            }
            storePassword =
                releaseSigningEnvironment.getValue("PADREMOTE_KEYSTORE_PASSWORD").orEmpty()
            keyAlias = releaseSigningEnvironment.getValue("PADREMOTE_KEY_ALIAS").orEmpty()
            keyPassword =
                releaseSigningEnvironment.getValue("PADREMOTE_KEY_PASSWORD").orEmpty()
        }
    }

    defaultConfig {
        applicationId = "com.padremote.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }

    buildTypes {
        release {
            signingConfig = signingConfigs.getByName("release")
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
    }
}

dependencies {
    // Compose BOM pins every androidx.compose.* version (PLAN.md Section 9).
    val composeBom = platform("androidx.compose:compose-bom:2024.10.01")
    implementation(composeBom)

    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    // M6: saved settings (Section 9). Exact version, released well over two weeks ago.
    implementation("androidx.datastore:datastore-preferences:1.1.1")
    // M7: QR scanning through Google Play services (Section 9). No camera permission is
    // needed; the scanner is a Play-services module. 16.1.0 is the stable release.
    implementation("com.google.android.gms:play-services-code-scanner:16.1.0")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")

    // (C-05) Test-only: unit tests run on the JVM in GitHub Actions, never in the APK.
    testImplementation("junit:junit:4.13.2")

    debugImplementation("androidx.compose.ui:ui-tooling")
}
