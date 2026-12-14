package io.github.jerryjh.faultratio.chart;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Repository;

import com.fasterxml.jackson.databind.ObjectMapper;

import io.github.jerryjh.faultratio.AppProperties;

/** 기동 시 도표 192개를 메모리에 올린다. 읽기 전용이라 DB 없이 충분하다. */
@Repository
public class ChartRepository {

    private static final Logger log = LoggerFactory.getLogger(ChartRepository.class);

    private final Map<String, Chart> byNo;

    public ChartRepository(ObjectMapper mapper, AppProperties props) {
        Map<String, Chart> map = new LinkedHashMap<>();
        try (var lines = Files.lines(props.chartsPath(), StandardCharsets.UTF_8)) {
            lines.filter(l -> !l.isBlank()).forEach(l -> {
                try {
                    Chart c = mapper.readValue(l, Chart.class);
                    map.put(c.chartNo(), c);
                } catch (IOException e) {
                    throw new UncheckedIOException(e);
                }
            });
        } catch (IOException e) {
            throw new UncheckedIOException("도표 파일을 읽을 수 없습니다: " + props.chartsPath().toAbsolutePath(), e);
        }
        this.byNo = Collections.unmodifiableMap(map);
        log.info("도표 {}개 로드 ({})", byNo.size(), props.chartsPath());
    }

    public Optional<Chart> findByNo(String chartNo) {
        return Optional.ofNullable(byNo.get(chartNo));
    }

    public int count() {
        return byNo.size();
    }
}
