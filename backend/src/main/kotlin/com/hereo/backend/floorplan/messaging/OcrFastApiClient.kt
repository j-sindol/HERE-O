package com.hereo.backend.floorplan.messaging

import com.fasterxml.jackson.annotation.JsonIgnoreProperties
import com.fasterxml.jackson.annotation.JsonProperty
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.http.MediaType
import org.springframework.stereotype.Component
import org.springframework.web.client.RestClient
import org.springframework.web.client.RestClientException

@Component
class OcrFastApiClient(
    @Qualifier("ocrFastApiRestClient")
    private val restClient: RestClient,
) {
    fun enqueue(message: OcrRequestMessage): OcrFastApiAcceptedResponse {
        val response = try {
            restClient.post()
                .uri("/api/v1/floorplan/ocr/request")
                .contentType(MediaType.APPLICATION_JSON)
                .body(message)
                .retrieve()
                .body(OcrFastApiAcceptedResponse::class.java)
        } catch (ex: RestClientException) {
            throw OcrFastApiDispatchException("FastAPI OCR enqueue failed: ${ex.message}", ex)
        } ?: throw OcrFastApiDispatchException("FastAPI OCR enqueue returned an empty response")

        if (!response.accepted || !response.published || !response.routed) {
            throw OcrFastApiDispatchException(
                "FastAPI OCR enqueue was not routed: " +
                    "accepted=${response.accepted}, published=${response.published}, routed=${response.routed}",
            )
        }
        return response
    }
}

@JsonIgnoreProperties(ignoreUnknown = true)
data class OcrFastApiAcceptedResponse(
    val accepted: Boolean = false,
    @JsonProperty("floor_plan_id")
    val floorPlanId: Long? = null,
    @JsonProperty("building_id")
    val buildingId: Long? = null,
    val status: String? = null,
    val published: Boolean = false,
    val routed: Boolean = false,
    val publisher: String? = null,
)

class OcrFastApiDispatchException(
    message: String,
    cause: Throwable? = null,
) : RuntimeException(message, cause)
