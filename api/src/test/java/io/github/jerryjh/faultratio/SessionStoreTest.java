package io.github.jerryjh.faultratio;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.nio.file.Path;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;

import org.junit.jupiter.api.Test;

import io.github.jerryjh.faultratio.search.SearchSession;
import io.github.jerryjh.faultratio.search.SessionStore;
import io.github.jerryjh.faultratio.web.NotFoundException;

class SessionStoreTest {

    static class MutableClock extends Clock {
        Instant now = Instant.parse("2026-12-15T00:00:00Z");
        @Override public ZoneOffset getZone() { return ZoneOffset.UTC; }
        @Override public Clock withZone(java.time.ZoneId zone) { return this; }
        @Override public Instant instant() { return now; }
    }

    private SessionStore store(MutableClock clock, int max) {
        var props = new AppProperties(Path.of("x"), null, new AppProperties.Session(Duration.ofMinutes(30), max));
        return new SessionStore(props, clock);
    }

    @Test
    void 만료된_세션은_404() {
        var clock = new MutableClock();
        var store = store(clock, 10);
        SearchSession s = store.create("문장");
        clock.now = clock.now.plus(Duration.ofMinutes(31));
        assertThatThrownBy(() -> store.get(s.id())).isInstanceOf(NotFoundException.class);
    }

    @Test
    void 사용하면_만료가_연장된다() {
        var clock = new MutableClock();
        var store = store(clock, 10);
        SearchSession s = store.create("문장");
        clock.now = clock.now.plus(Duration.ofMinutes(20));
        store.get(s.id());
        clock.now = clock.now.plus(Duration.ofMinutes(20));
        assertThat(store.get(s.id()).text()).isEqualTo("문장");
    }

    @Test
    void 최대_개수를_넘으면_가장_오래된_세션부터_지운다() {
        var clock = new MutableClock();
        var store = store(clock, 2);
        SearchSession a = store.create("a");
        clock.now = clock.now.plusSeconds(1);
        SearchSession b = store.create("b");
        clock.now = clock.now.plusSeconds(1);
        store.create("c");
        assertThatThrownBy(() -> store.get(a.id())).isInstanceOf(NotFoundException.class);
        assertThat(store.get(b.id()).text()).isEqualTo("b");
    }
}
