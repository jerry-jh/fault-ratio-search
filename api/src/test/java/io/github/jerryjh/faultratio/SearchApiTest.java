package io.github.jerryjh.faultratio;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.nullValue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import io.github.jerryjh.faultratio.engine.EngineClient;
import io.github.jerryjh.faultratio.engine.EngineDtos.Hit;
import io.github.jerryjh.faultratio.engine.EngineDtos.Question;
import io.github.jerryjh.faultratio.engine.EngineDtos.SearchResult;
import io.github.jerryjh.faultratio.engine.EngineUnavailableException;

/** 검색 엔진은 목(mock)으로 두고, 실제 도표 데이터(data/charts.jsonl)로 API 흐름을 검증한다. */
@SpringBootTest
@AutoConfigureMockMvc
class SearchApiTest {

    static final String TEXT = "교차로에서 좌회전하다가 맞은편에서 오던 직진 차랑 부딪혔어요";
    static final Question SIGNAL = new Question("signal", "사고 장소에 신호등이 있었나요?", List.of("없음", "있음"));

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper om;
    @MockBean EngineClient engine;

    private String body(Object o) throws Exception {
        return om.writeValueAsString(o);
    }

    private String startSession() throws Exception {
        when(engine.search(eq(TEXT), eq(Map.of()), anyInt())).thenReturn(new SearchResult(
                List.of(new Hit("차15-1", 0.9, "B"), new Hit("차2-5", 0.8, "A")), SIGNAL));
        String json = mvc.perform(post("/api/search").contentType(MediaType.APPLICATION_JSON)
                        .content(body(Map.of("text", TEXT))))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        JsonNode n = om.readTree(json);
        return n.get("sessionId").asText();
    }

    @Test
    void 검색하면_도표정보와_역할문장과_질문을_준다() throws Exception {
        when(engine.search(eq(TEXT), eq(Map.of()), anyInt())).thenReturn(new SearchResult(
                List.of(new Hit("차12-1", 0.9, "A"), new Hit("차15-1", 0.5, null)), SIGNAL));

        mvc.perform(post("/api/search").contentType(MediaType.APPLICATION_JSON).content(body(Map.of("text", TEXT))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.results[0].chartNo").value("차12-1"))
                .andExpect(jsonPath("$.results[0].title").value("우측도로 직진 대 좌측도로 직진(동일폭)"))
                .andExpect(jsonPath("$.results[0].myRole").value("A"))
                .andExpect(jsonPath("$.results[0].roleSentence").value(containsString("기본과실 40%")))
                .andExpect(jsonPath("$.results[0].faultVaries").value(true))
                .andExpect(jsonPath("$.results[1].myRole").value(nullValue()))
                .andExpect(jsonPath("$.results[1].parties.length()").value(2))
                .andExpect(jsonPath("$.question.attr").value("signal"))
                .andExpect(jsonPath("$.notice").value(containsString("법적 효력")));
    }

    @Test
    void 질문에_답하면_답을_넣어_다시_검색하고_더_묻지_않는다() throws Exception {
        String id = startSession();
        when(engine.search(eq(TEXT), eq(Map.of("signal", "있음")), anyInt())).thenReturn(new SearchResult(
                List.of(new Hit("차2-5", 0.8, "A")), null));

        mvc.perform(post("/api/search/{id}/answer", id).contentType(MediaType.APPLICATION_JSON)
                        .content(body(Map.of("attr", "signal", "value", "있음"))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.results[0].chartNo").value("차2-5"))
                .andExpect(jsonPath("$.answers.signal").value("있음"))
                .andExpect(jsonPath("$.question").value(nullValue()));
        verify(engine).search(eq(TEXT), eq(Map.of("signal", "있음")), anyInt());

        // 질문은 1회만: 두 번째 답은 거절
        mvc.perform(post("/api/search/{id}/answer", id).contentType(MediaType.APPLICATION_JSON)
                        .content(body(Map.of("attr", "signal", "value", "없음"))))
                .andExpect(status().isBadRequest());
    }

    @Test
    void 모르겠어요는_null로_전달된다() throws Exception {
        String id = startSession();
        Map<String, String> unknown = new HashMap<>();
        unknown.put("signal", null);
        when(engine.search(eq(TEXT), eq(unknown), anyInt())).thenReturn(new SearchResult(List.of(), null));

        Map<String, Object> req = new HashMap<>();
        req.put("attr", "signal");
        req.put("value", null);
        mvc.perform(post("/api/search/{id}/answer", id).contentType(MediaType.APPLICATION_JSON).content(body(req)))
                .andExpect(status().isOk());
        verify(engine).search(eq(TEXT), eq(unknown), anyInt());
    }

    @Test
    void 질문과_다른_항목이나_선택지에_없는_답은_400() throws Exception {
        String id = startSession();
        mvc.perform(post("/api/search/{id}/answer", id).contentType(MediaType.APPLICATION_JSON)
                        .content(body(Map.of("attr", "place", "value", "교차로"))))
                .andExpect(status().isBadRequest());
        mvc.perform(post("/api/search/{id}/answer", id).contentType(MediaType.APPLICATION_JSON)
                        .content(body(Map.of("attr", "signal", "value", "아마도"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value(containsString("선택지에 없는 답")));
    }

    @Test
    void 없는_세션은_404() throws Exception {
        mvc.perform(post("/api/search/{id}/answer", "nope").contentType(MediaType.APPLICATION_JSON)
                        .content(body(Map.of("attr", "signal", "value", "있음"))))
                .andExpect(status().isNotFound());
    }

    @Test
    void 너무_짧은_문장은_400() throws Exception {
        mvc.perform(post("/api/search").contentType(MediaType.APPLICATION_JSON).content(body(Map.of("text", " 사고 "))))
                .andExpect(status().isBadRequest());
    }

    @Test
    void 엔진이_죽으면_503() throws Exception {
        when(engine.search(any(), any(), anyInt())).thenThrow(new EngineUnavailableException("검색 엔진에 연결할 수 없습니다", null));
        mvc.perform(post("/api/search").contentType(MediaType.APPLICATION_JSON).content(body(Map.of("text", TEXT))))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.detail").value(containsString("다시 시도")));
    }
}
