package io.github.jerryjh.faultratio.chart;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import io.github.jerryjh.faultratio.web.NotFoundException;

@RestController
@RequestMapping("/api/charts")
public class ChartController {

    private final ChartRepository charts;

    public ChartController(ChartRepository charts) {
        this.charts = charts;
    }

    @GetMapping("/{chartNo}")
    public Chart get(@PathVariable String chartNo) {
        return charts.findByNo(chartNo).orElseThrow(() -> new NotFoundException("도표를 찾을 수 없습니다: " + chartNo));
    }
}
