package io.github.jerryjh.faultratio.engine;

import java.util.List;
import java.util.Map;

import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

/** Python 검색 엔진(src/server.py)과 주고받는 형식. */
public final class EngineDtos {

    private EngineDtos() {}

    public record SearchRequest(String text, Map<String, String> answers, int k) {}

    public record SearchResult(List<Hit> hits, Question question) {}

    /** role: 사용자가 도표의 A/B 중 어느 쪽인지. 판단 보류면 null */
    @JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
    public record Hit(String chartNo, double score, String role) {}

    /** 후보를 가장 잘 가르는 질문 1개. options는 실제로 후보를 가르는 값만 */
    public record Question(String attr, String text, List<String> options) {}
}
