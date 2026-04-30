package com.hereo.backend.config

import org.springframework.context.annotation.Configuration
import org.springframework.web.bind.annotation.RestController
import org.springframework.web.servlet.config.annotation.PathMatchConfigurer
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer

@Configuration
class WebConfiguration : WebMvcConfigurer {
    override fun configurePathMatch(configurer: PathMatchConfigurer) {
        configurer.addPathPrefix(API_PREFIX) { handlerType ->
            handlerType.isAnnotationPresent(RestController::class.java)
        }
    }

    companion object {
        const val API_PREFIX = "/api/v1"
    }
}
