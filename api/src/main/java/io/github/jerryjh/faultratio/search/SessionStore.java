package io.github.jerryjh.faultratio.search;

import java.time.Clock;
import java.time.Instant;
import java.util.Comparator;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

import org.springframework.stereotype.Component;

import io.github.jerryjh.faultratio.AppProperties;
import io.github.jerryjh.faultratio.web.NotFoundException;

/**
 * 메모리 세션 저장소. 데모 규모라 단일 인스턴스를 가정한다.
 * 서버를 여러 대로 늘리면 Redis 같은 공유 저장소로 바꿔야 한다.
 */
@Component
public class SessionStore {

    private final Map<String, SearchSession> sessions = new ConcurrentHashMap<>();
    private final AppProperties.Session props;
    private final Clock clock;

    public SessionStore(AppProperties props, Clock clock) {
        this.props = props.session();
        this.clock = clock;
    }

    public SearchSession create(String text) {
        Instant now = clock.instant();
        evictExpired(now);
        while (sessions.size() >= props.maxSessions()) {
            sessions.values().stream().min(Comparator.comparing(SearchSession::lastAccess))
                    .ifPresent(s -> sessions.remove(s.id()));
        }
        var s = new SearchSession(UUID.randomUUID().toString(), text, now);
        sessions.put(s.id(), s);
        return s;
    }

    public SearchSession get(String id) {
        Instant now = clock.instant();
        SearchSession s = sessions.get(id);
        if (s == null || expired(s, now)) {
            sessions.remove(id);
            throw new NotFoundException("검색 세션이 없거나 만료되었습니다. 처음부터 다시 검색해 주세요.");
        }
        s.touch(now);
        return s;
    }

    int size() {
        return sessions.size();
    }

    private void evictExpired(Instant now) {
        sessions.values().removeIf(s -> expired(s, now));
    }

    private boolean expired(SearchSession s, Instant now) {
        return s.lastAccess().plus(props.ttl()).isBefore(now);
    }
}
