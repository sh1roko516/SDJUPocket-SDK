pluginManagement {
    repositories {
        mavenCentral()
        maven("https://maven.aliyun.com/repository/public")
    }
    resolutionStrategy.eachPlugin {
        if (requested.id.id == "org.jetbrains.kotlin.jvm") {
            useModule("org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.20")
        }
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        exclusiveContent {
            forRepository { maven { url = rootDir.resolve("vendor/sdk").toURI() } }
            filter { includeModule("com.sh1roko.sdjupocket", "adapter-api") }
        }
        mavenCentral()
        maven("https://maven.aliyun.com/repository/public")
    }
}

rootProject.name = "harbor-adapter"
