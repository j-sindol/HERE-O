package com.hereo.backend.device.service

import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.device.dto.RegisterRpiRequest
import com.hereo.backend.device.dto.RegisterRpiResponse
import com.hereo.backend.device.exception.DeviceErrorCode
import com.hereo.backend.device.messaging.HomeAssignmentPublisher
import com.hereo.backend.entity.RpiDevice
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.RpiDeviceRepository
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import kotlin.jvm.optionals.getOrNull

@Service
class RpiService(
    private val homeRepository: HomeRepository,
    private val rpiDeviceRepository: RpiDeviceRepository,
    private val homeAssignmentPublisher: HomeAssignmentPublisher,
) {

    @Transactional
    fun register(homeId: String, request: RegisterRpiRequest): RegisterRpiResponse {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(DeviceErrorCode.HOME_NOT_FOUND)

        rpiDeviceRepository.findByHomeId(home.homeId)?.let {
            throw BusinessException(DeviceErrorCode.RPI_ALREADY_REGISTERED)
        }
        rpiDeviceRepository.findById(request.rpiDeviceId).getOrNull()?.let {
            throw BusinessException(DeviceErrorCode.RPI_ALREADY_REGISTERED)
        }

        val saved = rpiDeviceRepository.saveAndFlush(
            RpiDevice(
                rpiDeviceId = request.rpiDeviceId,
                homeId = home.homeId,
            )
        )

        val published = homeAssignmentPublisher.publish(
            serialNumber = saved.rpiDeviceId,
            homeId = home.homeId,
            deviceType = HomeAssignmentPublisher.DeviceType.RPI,
        )

        return RegisterRpiResponse(
            homeId = home.homeId,
            rpi = RegisterRpiResponse.RpiInfo(rpiDeviceId = saved.rpiDeviceId),
            registeredAt = saved.registeredAt!!,
            homeAssignmentPublished = published,
        )
    }

    @Transactional
    fun delete(homeId: String) {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(DeviceErrorCode.HOME_NOT_FOUND)
        val rpi = rpiDeviceRepository.findByHomeId(home.homeId)
            ?: throw BusinessException(DeviceErrorCode.RPI_NOT_FOUND)
        rpiDeviceRepository.delete(rpi)
        homeAssignmentPublisher.clearRetained(rpi.rpiDeviceId)
    }
}
