package com.hereo.backend.baseline.messaging

import java.time.OffsetDateTime
import java.util.UUID

data class BaselineComputeMessage(
    val sessionId: UUID,
    val homeId: String,
    // raw CSI S3
    val s3RawCsiKey: String,
    val s3RawCsiUrl: String,
    // collection artifacts S3 (nullable — RPi가 collection_artifacts를 전송한 경우에만 설정)
    val s3EventsKey: String? = null,
    val s3EventsUrl: String? = null,
    val s3LabeledEventsKey: String? = null,
    val s3LabeledEventsUrl: String? = null,
    val s3RunMetaKey: String? = null,
    val s3RunMetaUrl: String? = null,
    // match 통계
    val nEvents: Int? = null,
    val nLabeledEvents: Int? = null,
    val matchWindowMs: Int? = null,
    val matchDeltaP50Ms: Long? = null,
    val matchDeltaP95Ms: Long? = null,
    // raw CSI 메타
    val nFrames: Int,
    val nNodes: Int,
    val nSubcarriers: Int,
    val requestedAt: OffsetDateTime,
)
