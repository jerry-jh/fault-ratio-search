package io.github.jerryjh.faultratio.search;

import java.time.Instant;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

import io.github.jerryjh.faultratio.engine.EngineDtos.Question;

/** 문장 1개에 대한 검색 대화. 엔진은 상태가 없어서 문장과 답을 여기서 들고 있다. */
public class SearchSession {

    private final String id;
    private final String text;
    private final Map<String, String> answers = new LinkedHashMap<>();
    private Question pending;
    private volatile Instant lastAccess;

    SearchSession(String id, String text, Instant now) {
        this.id = id;
        this.text = text;
        this.lastAccess = now;
    }

    public String id() { return id; }

    public String text() { return text; }

    public synchronized Map<String, String> answers() {
        return Collections.unmodifiableMap(new LinkedHashMap<>(answers));
    }

    public synchronized Question pending() { return pending; }

    synchronized void ask(Question q) { this.pending = q; }

    /** 질문에 답을 기록한다. value null = "모르겠어요" */
    synchronized void answer(String attr, String value) {
        answers.put(attr, value);
        pending = null;
    }

    Instant lastAccess() { return lastAccess; }

    void touch(Instant now) { this.lastAccess = now; }
}
