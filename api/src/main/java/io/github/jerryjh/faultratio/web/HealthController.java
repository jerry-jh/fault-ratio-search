package io.github.jerryjh.faultratio.web;

import java.util.Map;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import io.github.jerryjh.faultratio.chart.ChartRepository;
import io.github.jerryjh.faultratio.engine.EngineClient;

@RestController
public class HealthController {

    private final ChartRepository charts;
    private final EngineClient engine;

    public HealthController(ChartRepository charts, EngineClient engine) {
        this.charts = charts;
        this.engine = engine;
    }

    @GetMapping("/api/health")
    public Map<String, Object> health() {
        return Map.of("charts", charts.count(), "engine", engine.isUp() ? "up" : "down");
    }
}
