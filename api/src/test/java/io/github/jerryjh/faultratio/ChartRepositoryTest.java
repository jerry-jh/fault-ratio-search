package io.github.jerryjh.faultratio;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;

import io.github.jerryjh.faultratio.chart.Chart;
import io.github.jerryjh.faultratio.chart.ChartRepository;
import io.github.jerryjh.faultratio.engine.EngineClient;

@SpringBootTest
class ChartRepositoryTest {

    @Autowired ChartRepository charts;
    @MockBean EngineClient engine;

    @Test
    void 도표_192개를_읽는다() {
        assertThat(charts.count()).isEqualTo(192);
    }

    @Test
    void 도표_필드가_매핑된다() {
        Chart c = charts.findByNo("차12-1").orElseThrow();
        assertThat(c.baseFault()).containsEntry("A", 40).containsEntry("B", 60);
        assertThat(c.roles()).containsKeys("A", "B");
        assertThat(c.faultVaries()).isTrue();
        assertThat(c.situationText()).doesNotContain("⊙");
        assertThat(c.modifiers()).isNotEmpty();
    }

    @Test
    void 보행자_도표는_보와_차() {
        Chart c = charts.findByNo("보1").orElseThrow();
        assertThat(c.roles()).containsKeys("보", "차");
        assertThat(c.baseFault()).containsKeys("보행자", "차");
    }
}
