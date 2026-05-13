package com.hereo.backend.config

import org.springframework.boot.context.properties.EnableConfigurationProperties
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import software.amazon.awssdk.auth.credentials.AwsBasicCredentials
import software.amazon.awssdk.auth.credentials.DefaultCredentialsProvider
import software.amazon.awssdk.auth.credentials.StaticCredentialsProvider
import software.amazon.awssdk.regions.Region
import software.amazon.awssdk.services.s3.S3Client
import software.amazon.awssdk.services.s3.presigner.S3Presigner
import java.net.URI

@Configuration
@EnableConfigurationProperties(AwsS3Properties::class)
class AwsS3Configuration(private val props: AwsS3Properties) {

    @Bean
    fun s3Client(): S3Client = S3Client.builder()
        .region(Region.of(props.region))
        .credentialsProvider(credentialsProvider())
        .apply {
            props.s3.endpointOverride?.let {
                endpointOverride(URI.create(it))
                forcePathStyle(true)  // MinIO/LocalStack 호환
            }
        }
        .build()

    @Bean
    fun s3Presigner(): S3Presigner = S3Presigner.builder()
        .region(Region.of(props.region))
        .credentialsProvider(credentialsProvider())
        .apply {
            props.s3.endpointOverride?.let {
                endpointOverride(URI.create(it))
            }
        }
        .build()

    private fun credentialsProvider() =
        if (props.accessKey.isNotBlank() && props.secretKey.isNotBlank()) {
            StaticCredentialsProvider.create(
                AwsBasicCredentials.create(props.accessKey, props.secretKey)
            )
        } else {
            DefaultCredentialsProvider.create()
        }
}
