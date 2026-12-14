package io.github.jerryjh.faultratio.search;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import io.github.jerryjh.faultratio.chart.Chart;
import io.github.jerryjh.faultratio.chart.ChartRepository;
import io.github.jerryjh.faultratio.engine.EngineClient;
import io.github.jerryjh.faultratio.engine.EngineDtos.Hit;
import io.github.jerryjh.faultratio.engine.EngineDtos.Question;
import io.github.jerryjh.faultratio.engine.EngineDtos.SearchResult;
import io.github.jerryjh.faultratio.search.SearchDtos.Party;
import io.github.jerryjh.faultratio.search.SearchDtos.Result;
import io.github.jerryjh.faultratio.search.SearchDtos.SearchResponse;
import io.github.jerryjh.faultratio.web.BadRequestException;

@Service
public class SearchService {

    static final int TOP_K = 5;
    static final int SITUATION_MAX = 200;
    static final String NOTICE = "개인 학습용 데모입니다. 실제 과실비율은 사고 경위와 수정요소에 따라 달라지며, "
            + "이 결과는 법적 효력이 없습니다. 결과는 과실비율 인정기준(2023.6) 도표를 검색한 것입니다.";

    private static final Logger log = LoggerFactory.getLogger(SearchService.class);

    private final EngineClient engine;
    private final ChartRepository charts;
    private final SessionStore sessions;

    public SearchService(EngineClient engine, ChartRepository charts, SessionStore sessions) {
        this.engine = engine;
        this.charts = charts;
        this.sessions = sessions;
    }

    /** 첫 검색: 후보 5개 + (필요하면) 되묻기 질문 1개 */
    public SearchResponse start(String rawText) {
        String text = rawText.strip();
        SearchSession s = sessions.create(text);
        SearchResult r = engine.search(text, Map.of(), TOP_K);
        s.ask(r.question());
        // 사고 문장은 개인정보가 섞일 수 있어 로그에 남기지 않는다
        log.info("search session={} len={} top1={} asked={}", s.id(), text.length(),
                r.hits().isEmpty() ? "-" : r.hits().get(0).chartNo(), r.question() != null);
        return toResponse(s, r);
    }

    /** 되묻기 답을 반영해 후보를 다시 정렬한다. 질문은 1회만 한다(README 3.5에서 평가한 방식). */
    public SearchResponse answer(String sessionId, String attr, String value) {
        SearchSession s = sessions.get(sessionId);
        Question q = s.pending();
        if (q == null) {
            throw new BadRequestException("지금은 답할 질문이 없습니다.");
        }
        if (!q.attr().equals(attr)) {
            throw new BadRequestException("질문한 항목(" + q.attr() + ")에 대한 답이 아닙니다.");
        }
        if (value != null && !q.options().contains(value)) {
            throw new BadRequestException("선택지에 없는 답입니다: " + value);
        }
        s.answer(attr, value);
        SearchResult r = engine.search(s.text(), s.answers(), TOP_K);
        log.info("answer session={} attr={} value={} top1={}", s.id(), attr, value,
                r.hits().isEmpty() ? "-" : r.hits().get(0).chartNo());
        return toResponse(s, new SearchResult(r.hits(), null));
    }

    private SearchResponse toResponse(SearchSession s, SearchResult r) {
        List<Result> results = new ArrayList<>();
        int rank = 1;
        for (Hit h : r.hits()) {
            Chart c = charts.findByNo(h.chartNo()).orElse(null);
            if (c == null) {
                log.warn("엔진이 모르는 도표를 반환: {}", h.chartNo());
                continue;
            }
            results.add(toResult(rank++, c, h));
        }
        return new SearchResponse(s.id(), s.text(), results, r.question(), s.answers(), NOTICE);
    }

    static Result toResult(int rank, Chart c, Hit h) {
        List<Party> parties = new ArrayList<>();
        Map<String, String> roles = c.roles() == null ? Map.of() : c.roles();
        roles.forEach((key, desc) -> parties.add(new Party(key, desc, faultOf(c, key))));

        String my = h.role() != null && roles.containsKey(h.role()) ? h.role() : null;
        String sentence = null;
        if (my != null) {
            String other = "A".equals(my) ? "B" : "A";
            Integer mine = faultOf(c, my);
            sentence = "당신은 " + my + " 차량(" + roles.get(my) + ")"
                    + (mine == null ? "" : ", 기본과실 " + mine + "%")
                    + (roles.containsKey(other) ? " · 상대 " + other + "(" + roles.get(other) + ") "
                            + (faultOf(c, other) == null ? "" : faultOf(c, other) + "%") : "")
                    + (c.faultVaries() ? " (진입 순서 등 상황에 따라 다름)" : "");
        }
        String situation = c.situationText();
        if (situation.length() > SITUATION_MAX) {
            situation = situation.substring(0, SITUATION_MAX) + "…";
        }
        return new Result(rank, c.chartNo(), c.category(), c.title(), situation, h.score(),
                parties, my, sentence, c.faultVaries());
    }

    /** 보행자 도표는 역할 키가 '보', 기본과실 키가 '보행자'로 다르다 */
    private static Integer faultOf(Chart c, String key) {
        if (c.baseFault() == null) {
            return null;
        }
        Integer f = c.baseFault().get(key);
        return f != null ? f : c.baseFault().get("보".equals(key) ? "보행자" : key);
    }
}
