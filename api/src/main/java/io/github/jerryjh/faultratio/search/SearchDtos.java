package io.github.jerryjh.faultratio.search;

import java.util.List;
import java.util.Map;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import io.github.jerryjh.faultratio.engine.EngineDtos.Question;

public final class SearchDtos {

    private SearchDtos() {}

    public record SearchRequest(
            @NotBlank(message = "사고 상황을 입력해 주세요")
            @Size(min = 5, max = 300, message = "사고 상황은 5~300자로 입력해 주세요")
            String text) {}

    /** value가 null이면 "모르겠어요" */
    public record AnswerRequest(@NotBlank String attr, String value) {}

    public record SearchResponse(
            String sessionId,
            String query,
            List<Result> results,
            Question question,
            Map<String, String> answers,
            String notice) {}

    public record Result(
            int rank,
            String chartNo,
            String category,
            String title,
            String situation,
            double score,
            List<Party> parties,
            String myRole,
            String roleSentence,
            boolean faultVaries) {}

    /** 도표의 당사자 (A/B 또는 보행자/차)와 기본과실 */
    public record Party(String key, String description, Integer fault) {}
}
