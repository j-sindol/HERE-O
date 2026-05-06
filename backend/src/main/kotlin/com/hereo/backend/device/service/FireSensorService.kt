package com.hereo.backend.device.service

import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.device.dto.RegisterFireSensorRequest
import com.hereo.backend.device.dto.RegisterFireSensorResponse
import com.hereo.backend.device.exception.DeviceErrorCode
import com.hereo.backend.device.messaging.HomeAssignmentPublisher
import com.hereo.backend.entity.FireSensor
import com.hereo.backend.repository.FireSensorRepository
import com.hereo.backend.repository.HomeRepository
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import kotlin.jvm.optionals.getOrNull

@Service
class FireSensorService(
    private val homeRepository: HomeRepository,
    private val fireSensorRepository: FireSensorRepository,
    private val homeAssignmentPublisher: HomeAssignmentPublisher,
) {

    @Transactional
    fun register(homeId: String, request: RegisterFireSensorRequest): RegisterFireSensorResponse {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(DeviceErrorCode.HOME_NOT_FOUND)

        fireSensorRepository.findByHomeId(home.homeId)?.let {
            throw BusinessException(DeviceErrorCode.FIRE_SENSOR_ALREADY_REGISTERED)
        }
        fireSensorRepository.findById(request.serialNumber).getOrNull()?.let {
            throw BusinessException(DeviceErrorCode.FIRE_SENSOR_ALREADY_REGISTERED)
        }

        val saved = fireSensorRepository.saveAndFlush(
            FireSensor(
                serialNumber = request.serialNumber,
                homeId = home.homeId,
            )
        )

        val published = homeAssignmentPublisher.publish(
            serialNumber = saved.serialNumber,
            homeId = home.homeId,
            deviceType = HomeAssignmentPublisher.DeviceType.FIRE_SENSOR,
        )

        return RegisterFireSensorResponse(
            homeId = home.homeId,
            fireSensor = RegisterFireSensorResponse.FireSensorInfo(saved.serialNumber),
            registeredAt = saved.registeredAt!!,
            homeAssignmentPublished = published,
        )
    }

    @Transactional
    fun delete(homeId: String) {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(DeviceErrorCode.HOME_NOT_FOUND)
        val sensor = fireSensorRepository.findByHomeId(home.homeId)
            ?: throw BusinessException(DeviceErrorCode.FIRE_SENSOR_NOT_FOUND)

        fireSensorRepository.delete(sensor)
        homeAssignmentPublisher.clearRetained(sensor.serialNumber)
    }
}
