package com.hereo.backend.config

import org.springframework.boot.context.properties.ConfigurationProperties

@ConfigurationProperties(prefix = "aws")
data class AwsS3Properties(
    val region: String,
    val accessKey: String,
    val secretKey: String,
    val s3: S3Properties,
) {
    data class S3Properties(
        val bucket: String,
        val presignedPutExpirySeconds: Long,
        val presignedGetExpirySeconds: Long,
        val endpointOverride: String? = null,  // 로컬 테스트용 (MinIO 등)
    )
}
