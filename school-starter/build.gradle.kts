import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    kotlin("jvm")
    `java-library`
    `maven-publish`
}

group = "example.harbor"
version = "0.2.0"

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
    withSourcesJar()
}
kotlin { compilerOptions.jvmTarget.set(JvmTarget.JVM_17) }

dependencies {
    // Only the host provides contract classes at runtime.
    val apiVersion = providers.gradleProperty("adapterApiVersion").get()
    val api = "com.sh1roko.sdjupocket:adapter-api:$apiVersion"
    compileOnly(api)
    testImplementation(api)
    testImplementation("junit:junit:4.13.2")
}

publishing {
    publications {
        create<MavenPublication>("school") { from(components["java"]) }
    }
    repositories {
        maven {
            name = "localSchool"
            url = layout.buildDirectory.dir("repository").get().asFile.toURI()
        }
    }
}
tasks.withType<AbstractPublishToMaven>().configureEach { dependsOn(tasks.check) }
