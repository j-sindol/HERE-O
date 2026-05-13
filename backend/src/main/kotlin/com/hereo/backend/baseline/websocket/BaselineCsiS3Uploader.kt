package com.hereo.backend.baseline.websocket

import com.hereo.backend.config.AwsS3Properties
import org.slf4j.LoggerFactory
import org.springframework.scheduling.annotation.Async
import org.springframework.stereotype.Component
import software.amazon.awssdk.core.sync.RequestBody
import software.amazon.awssdk.services.s3.S3Client
import software.amazon.awssdk.services.s3.model.AbortMultipartUploadRequest
import software.amazon.awssdk.services.s3.model.PutObjectRequest
import software.amazon.awssdk.services.s3.model.CompleteMultipartUploadRequest
import software.amazon.awssdk.services.s3.model.CompletedMultipartUpload
import software.amazon.awssdk.services.s3.model.CompletedPart
import software.amazon.awssdk.services.s3.model.CreateMultipartUploadRequest
import software.amazon.awssdk.services.s3.model.UploadPartRequest
import software.amazon.awssdk.services.s3.presigner.S3Presigner
import software.amazon.awssdk.services.s3.presigner.model.GetObjectPresignRequest
import software.amazon.awssdk.services.s3.model.GetObjectRequest
import java.time.Duration
import java.util.UUID

@Component
class BaselineCsiS3Uploader(
    private val s3Client: S3Client,
    private val s3Presigner: S3Presigner,
    private val awsS3Properties: AwsS3Properties,
) {
    private val log = LoggerFactory.getLogger(BaselineCsiS3Uploader::class.java)
    private val bucket get() = awsS3Properties.s3.bucket

    companion object {
        const val PART_SIZE_BYTES = 5 * 1024 * 1024  // 5 MB
    }

    /** session_start 시 Multipart 업로드 시작 → uploadId 반환 */
    fun initiateMultipart(homeId: String, sessionId: UUID): Pair<String, String> {
        val s3Key = "baseline/$homeId/$sessionId/raw_csi.jsonl"
        val uploadId = s3Client.createMultipartUpload(
            CreateMultipartUploadRequest.builder()
                .bucket(bucket)
                .key(s3Key)
                .contentType("application/x-ndjson")
                .build()
        ).uploadId()
        log.info("multipart initiated: homeId={}, sessionId={}, s3Key={}", homeId, sessionId, s3Key)
        return Pair(s3Key, uploadId)
    }

    /** 버퍼가 PART_SIZE_BYTES 이상이면 비동기로 Part 업로드 */
    @Async("baselineS3Executor")
    fun uploadPartAsync(
        s3Key: String,
        uploadId: String,
        partNumber: Int,
        data: ByteArray,
        completedParts: MutableList<CompletedPart>,
    ) {
        try {
            val response = s3Client.uploadPart(
                UploadPartRequest.builder()
                    .bucket(bucket)
                    .key(s3Key)
                    .uploadId(uploadId)
                    .partNumber(partNumber)
                    .contentLength(data.size.toLong())
                    .build(),
                RequestBody.fromBytes(data),
            )
            completedParts.add(
                CompletedPart.builder().partNumber(partNumber).eTag(response.eTag()).build()
            )
            log.debug("part uploaded: s3Key={}, part={}, size={}B", s3Key, partNumber, data.size)
        } catch (e: Exception) {
            log.error("part upload failed: s3Key={}, part={}", s3Key, partNumber, e)
        }
    }

    /** 마지막 Part 업로드 + Multipart Complete */
    fun completeMultipart(
        s3Key: String,
        uploadId: String,
        lastPartData: ByteArray?,
        completedParts: MutableList<CompletedPart>,
        lastPartNumber: Int,
    ) {
        if (lastPartData != null && lastPartData.isNotEmpty()) {
            val response = s3Client.uploadPart(
                UploadPartRequest.builder()
                    .bucket(bucket)
                    .key(s3Key)
                    .uploadId(uploadId)
                    .partNumber(lastPartNumber)
                    .contentLength(lastPartData.size.toLong())
                    .build(),
                RequestBody.fromBytes(lastPartData),
            )
            completedParts.add(
                CompletedPart.builder().partNumber(lastPartNumber).eTag(response.eTag()).build()
            )
        }

        val sortedParts = completedParts.sortedBy { it.partNumber() }
        s3Client.completeMultipartUpload(
            CompleteMultipartUploadRequest.builder()
                .bucket(bucket)
                .key(s3Key)
                .uploadId(uploadId)
                .multipartUpload(
                    CompletedMultipartUpload.builder().parts(sortedParts).build()
                )
                .build()
        )
        log.info("multipart completed: s3Key={}, parts={}", s3Key, sortedParts.size)
    }

    /** 소규모 파일(events.jsonl, run_meta.json 등)을 S3에 단순 PUT 후 presigned URL 반환 */
    fun uploadFileAndPresign(s3Key: String, content: String, contentType: String): Pair<String, String> {
        s3Client.putObject(
            software.amazon.awssdk.services.s3.model.PutObjectRequest.builder()
                .bucket(bucket)
                .key(s3Key)
                .contentType(contentType)
                .contentLength(content.toByteArray(Charsets.UTF_8).size.toLong())
                .build(),
            RequestBody.fromString(content, Charsets.UTF_8),
        )
        log.debug("file uploaded: s3Key={}", s3Key)
        return Pair(s3Key, generatePresignedGetUrl(s3Key))
    }

    /** Multipart Complete 후 presigned GET URL 생성 (유효 1시간) */
    fun generatePresignedGetUrl(s3Key: String): String =
        s3Presigner.presignGetObject(
            GetObjectPresignRequest.builder()
                .signatureDuration(Duration.ofHours(1))
                .getObjectRequest(
                    GetObjectRequest.builder().bucket(bucket).key(s3Key).build()
                )
                .build()
        ).url().toString()

    /** WebSocket 비정상 종료 시 Multipart Abort */
    fun abortMultipart(s3Key: String, uploadId: String) {
        runCatching {
            s3Client.abortMultipartUpload(
                AbortMultipartUploadRequest.builder()
                    .bucket(bucket)
                    .key(s3Key)
                    .uploadId(uploadId)
                    .build()
            )
            log.info("multipart aborted: s3Key={}", s3Key)
        }.onFailure {
            log.warn("multipart abort failed: s3Key={}", s3Key, it)
        }
    }
}
