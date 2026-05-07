package com.hereo.backend.device.service

import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.device.dto.EspPowerOnResponse
import com.hereo.backend.device.dto.RegisterEspNodesRequest
import com.hereo.backend.device.dto.RegisterEspNodesResponse
import com.hereo.backend.device.dto.UpdateEspNodeRequest
import com.hereo.backend.device.dto.UpdateEspNodeResponse
import com.hereo.backend.device.exception.DeviceErrorCode
import com.hereo.backend.device.messaging.ControlEspPowerPublisher
import com.hereo.backend.device.messaging.ControlLayoutPublisher
import com.hereo.backend.entity.EspNode
import com.hereo.backend.entity.EspNodeId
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
    private val controlEspPowerPublisher: ControlEspPowerPublisher,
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

        val saved = espNodeRepository.saveAllAndFlush(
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

    @Transactional
    fun update(homeId: String, espNum: Int, request: UpdateEspNodeRequest): UpdateEspNodeResponse {
        val home = requireHomeWithPlan(homeId)
        val node = espNodeRepository.findById(EspNodeId(home.homeId, espNum)).getOrNull()
            ?: throw BusinessException(DeviceErrorCode.ESP_NODE_NOT_FOUND)

        node.x = request.x
        node.y = request.y

        val allNodes = espNodeRepository.findAllByHomeIdIn(listOf(home.homeId))
        val published = publishLayout(home, allNodes)

        return UpdateEspNodeResponse(
            homeId = home.homeId,
            espNum = node.espNum,
            x = node.x,
            y = node.y,
            updatedAt = node.updatedAt!!,
            layoutPublished = published,
        )
    }

    @Transactional
    fun delete(homeId: String, espNum: Int) {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(DeviceErrorCode.HOME_NOT_FOUND)
        val node = espNodeRepository.findById(EspNodeId(home.homeId, espNum)).getOrNull()
            ?: throw BusinessException(DeviceErrorCode.ESP_NODE_NOT_FOUND)
        espNodeRepository.delete(node)

        val remaining = espNodeRepository.findAllByHomeIdIn(listOf(home.homeId))
            .filter { it.espNum != espNum }
        publishLayout(home, remaining)
    }

    fun powerOn(homeId: String): EspPowerOnResponse {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(DeviceErrorCode.HOME_NOT_FOUND)
        val nodes = espNodeRepository.findAllByHomeIdIn(listOf(homeId))
        if (nodes.isEmpty()) {
            throw BusinessException(DeviceErrorCode.ESP_NODE_NOT_FOUND)
        }
        val published = controlEspPowerPublisher.publishOn(home.homeId)
        return EspPowerOnResponse(homeId = home.homeId, espPowerOnPublished = published)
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
