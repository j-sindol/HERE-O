package com.hereo.backend.repository

import com.hereo.backend.entity.EspNode
import com.hereo.backend.entity.EspNodeId
import org.springframework.data.jpa.repository.JpaRepository

interface EspNodeRepository : JpaRepository<EspNode, EspNodeId> {
    fun findAllByHomeIdIn(homeIds: Collection<String>): List<EspNode>
}
