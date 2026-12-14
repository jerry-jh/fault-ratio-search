package io.github.jerryjh.faultratio.chart;

import java.util.List;
import java.util.Map;

import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

/** 과실비율 인정기준 도표 1개 (data/charts.jsonl 한 줄). */
@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
public record Chart(
        String chartNo,
        String category,
        String group,
        String title,
        Map<String, String> roles,
        Map<String, Integer> baseFault,
        Map<String, Map<String, Integer>> baseCases,
        List<Modifier> modifiers,
        String situation) {

    public record Modifier(String party, String name, String value) {}

    /** 같은 도표 안에서 (가)/(나)/(다) 상황에 따라 기본과실이 달라지는지 */
    public boolean faultVaries() {
        return baseCases != null && baseCases.size() > 1;
    }

    /** PDF 글머리표(⊙)를 걷어낸 사고 상황 */
    public String situationText() {
        return situation == null ? "" : situation.replace("⊙", "").trim();
    }
}
