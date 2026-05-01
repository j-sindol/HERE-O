package com.hereo.backend.device.service

import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.device.dto.RegisterEspNodesRequest
import com.hereo.backend.device.dto.RegisterEspNodesResponse
import com.hereo.backend.device.exception.DeviceErrorCode
import com.hereo.backend.device.messaging.ControlLayoutPublisher
import com.hereo.backend.entity.EspNode
import com.hereo.backend.entity.Home
import com.hereo.backend.repository.EspNodeRepository
import com.hereo.backend.repository.FloorPlanMongoRepository
import com.hereo.backend.repository.FloorPlanRepository
import com.hereo.backend.repository.HomeRepository
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import kotlin.jvm.optionals.getOrNull

@Service
class EspNodeService(
    private val homeRepository: HomeRepository,
    private val espNodeRepository: EspNodeRepository,
    private val floorPlanRepository: FloorPlanRepository,
    private val floorPlanMongoRepository: FloorPlanMongoRepository,
    private val controlLayoutPublisher: ControlLayoutPublisher,
) {

    @Transactional
    fun registerBulk(homeId: String, request: RegisterEspNodesRequest): RegisterEspNodesResponse {
        val home = requireHomeWithPlan(homeId)

        val espNums = request.nodes.map { it.espNum }
        if (espNums.distinct().size != espNums.size) {
            throw BusinessException(DeviceErrorCode.DUPLICATE_ESP_NUM)
        }

        val existing = espNodeRepository.findAllByHomeIdIn(listOf(home.homeId))
        val existingNums = existing.map { it.espNum }.toSet()
        if (espNums.any { it in existingNums }) {
            throw BusinessException(DeviceErrorCode.DUPLICATE_ESP_NUM)
        }

        val saved = espNodeRepository.saveAll(
            request.nodes.map { node ->
                EspNode(
                    homeId = home.homeId,
                    espNum = node.espNum,
                    x = node.x,
                    y = node.y,
                )
            }
        )

        val allNodes = existing + saved
        val published = publishLayout(home, allNodes)

        return RegisterEspNodesResponse(
            homeId = home.homeId,
            nodes = saved.map {
                RegisterEspNodesResponse.NodeInfo(
                    espNum = it.espNum,
                    x = it.x,
                    y = it.y,
                    registeredAt = it.registeredAt!!,
                )
            },
            layoutPublished = published,
        )
    }

    private fun requireHomeWithPlan(homeId: String): Home {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(DeviceErrorCode.HOME_NOT_FOUND)
        if (home.homePlanId == null) {
            throw BusinessException(DeviceErrorCode.HOME_PLAN_NOT_MAPPED)
        }
        return home
    }

    private fun publishLayout(home: Home, allNodes: List<EspNode>): Boolean {
        val polygonJson = home.homePlanId
            ?.let { floorPlanRepository.findById(it).getOrNull() }
            ?.mongoDocId
            ?.let { floorPlanMongoRepository.findPolygonByDocId(it) }

        return controlLayoutPublisher.publish(
            homeId = home.homeId,
            polygonJson = polygonJson,
            espNodes = allNodes.map {
                ControlLayoutPublisher.EspNodeCoord(it.espNum, it.x, it.y)
            },
        )
    }
}
