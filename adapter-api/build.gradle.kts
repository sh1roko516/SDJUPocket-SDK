import org.jetbrains.kotlin.gradle.dsl.JvmTarget
import org.jetbrains.kotlin.gradle.dsl.abi.ExperimentalAbiValidation

plugins {
    kotlin("jvm")
    `java-library`
    `maven-publish`
}

group = "com.sh1roko.sdjupocket"
version = providers.gradleProperty("adapterApiVersion").get()

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
    withSourcesJar()
}

kotlin {
    compilerOptions.jvmTarget.set(JvmTarget.JVM_17)
    @OptIn(ExperimentalAbiValidation::class)
    abiValidation()
}

dependencies {
    testImplementation("junit:junit:4.13.2")
}

tasks.withType<AbstractPublishToMaven>().configureEach {
    dependsOn(tasks.check)
}

publishing {
    publications {
        create<MavenPublication>("adapterApi") {
            from(components["java"])
        }
    }
    repositories {
        maven {
            name = "sdk"
            url = layout.buildDirectory.dir("repository").get().asFile.toURI()
        }
    }
}
