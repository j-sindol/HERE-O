package com.hereo.backend.floorplan.messaging

import com.hereo.backend.config.OcrDispatchMode
import com.hereo.backend.config.OcrDispatchProperties
import java.time.OffsetDateTime
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Test
import org.mockito.Mockito.doThrow
import org.mockito.Mockito.mock
import org.mockito.Mockito.never
import org.mockito.Mockito.verify
import org.mockito.Mockito.verifyNoInteractions
import org.mockito.Mockito.`when`

class OcrRequestDispatcherTest {

    @Test
    fun `MQ mode publishes directly to RabbitMQ`() {
        val producer = mock(OcrRequestProducer::class.java)
        val fastApiClient = mock(OcrFastApiClient::class.java)
        val dispatcher = OcrRequestDispatcher(
            OcrDispatchProperties(mode = OcrDispatchMode.MQ),
            producer,
            fastApiClient,
        )

        dispatcher.dispatch(message())

        verify(producer).publish(message())
        verifyNoInteractions(fastApiClient)
    }

    @Test
    fun `FASTAPI mode calls FastAPI client`() {
        val producer = mock(OcrRequestProducer::class.java)
        val fastApiClient = mock(OcrFastApiClient::class.java)
        `when`(fastApiClient.enqueue(message())).thenReturn(
            OcrFastApiAcceptedResponse(
                accepted = true,
                floorPlanId = 42,
                buildingId = 7,
                status = "ACCEPTED",
                published = true,
                routed = true,
                publisher = "rabbitmq_management",
            )
        )
        val dispatcher = OcrRequestDispatcher(
            OcrDispatchProperties(mode = OcrDispatchMode.FASTAPI),
            producer,
            fastApiClient,
        )

        dispatcher.dispatch(message())

        verify(fastApiClient).enqueue(message())
        verify(producer, never()).publish(message())
    }

    @Test
    fun `FASTAPI mode falls back to RabbitMQ when enabled`() {
        val producer = mock(OcrRequestProducer::class.java)
        val fastApiClient = mock(OcrFastApiClient::class.java)
        doThrow(OcrFastApiDispatchException("boom"))
            .`when`(fastApiClient)
            .enqueue(message())
        val dispatcher = OcrRequestDispatcher(
            OcrDispatchProperties(
                mode = OcrDispatchMode.FASTAPI,
                fallbackToMq = true,
            ),
            producer,
            fastApiClient,
        )

        dispatcher.dispatch(message())

        verify(fastApiClient).enqueue(message())
        verify(producer).publish(message())
    }

    @Test
    fun `FASTAPI mode propagates failure when fallback is disabled`() {
        val producer = mock(OcrRequestProducer::class.java)
        val fastApiClient = mock(OcrFastApiClient::class.java)
        doThrow(OcrFastApiDispatchException("boom"))
            .`when`(fastApiClient)
            .enqueue(message())
        val dispatcher = OcrRequestDispatcher(
            OcrDispatchProperties(
                mode = OcrDispatchMode.FASTAPI,
                fallbackToMq = false,
            ),
            producer,
            fastApiClient,
        )

        assertThrows(OcrFastApiDispatchException::class.java) {
            dispatcher.dispatch(message())
        }
        verify(producer, never()).publish(message())
    }

    private fun message(): OcrRequestMessage = OcrRequestMessage(
        floorPlanId = 42,
        buildingId = 7,
        category = "FLOOR",
        s3ImageKey = "floor_plans/42/plan.png",
        s3ImageUrl = "https://example.test/floor_plans/42/plan.png",
        requestedAt = OffsetDateTime.parse("2026-05-10T00:00:00Z"),
    )
}
