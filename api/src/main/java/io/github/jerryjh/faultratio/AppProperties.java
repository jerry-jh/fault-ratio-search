package io.github.jerryjh.faultratio;

import java.nio.file.Path;
import java.time.Duration;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties("app")
public record AppProperties(Path chartsPath, Engine engine, Session session) {

    /** Python 검색 엔진 (src/server.py) */
    public record Engine(String baseUrl, Duration timeout) {}

    /** 되묻기 대화 세션 */
    public record Session(Duration ttl, int maxSessions) {}
}
