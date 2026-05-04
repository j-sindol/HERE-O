package com.hereo.backend.repository

import com.hereo.backend.entity.Building
import org.springframework.data.domain.Page
import org.springframework.data.domain.Pageable
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Query
import org.springframework.data.repository.query.Param

interface BuildingRepository : JpaRepository<Building, Long> {

    fun findByBuildingIdAndDeletedAtIsNull(buildingId: Long): Building?

    @Query(
        """
        SELECT b FROM Building b
        WHERE b.deletedAt IS NULL
          AND (CAST(:query AS string) IS NULL
               OR LOWER(b.name) LIKE LOWER(CONCAT('%', CAST(:query AS string), '%'))
               OR LOWER(b.address) LIKE LOWER(CONCAT('%', CAST(:query AS string), '%')))
        """
    )
    fun searchActive(@Param("query") query: String?, pageable: Pageable): Page<Building>
}
