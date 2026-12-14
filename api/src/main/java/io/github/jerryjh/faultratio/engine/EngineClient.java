package io.github.jerryjh.faultratio.engine;

import java.util.Map;

import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import io.github.jerryjh.faultratio.AppProperties;
import io.github.jerryjh.faultratio.engine.EngineDtos.SearchRequest;
import io.github.jerryjh.faultratio.engine.EngineDtos.SearchResult;

/** Python 검색 엔진 호출. 엔진은 상태가 없으므로 같은 입력이면 같은 결과를 준다. */
@Component
public class EngineClient {

    private final RestClient rest;

    public EngineClient(RestClient.Builder builder, AppProperties props) {
        var factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(props.engine().timeout());
        factory.setReadTimeout(props.engine().timeout());
        this.rest = builder.baseUrl(props.engine().baseUrl()).requestFactory(factory).build();
    }

    public SearchResult search(String text, Map<String, String> answers, int k) {
        try {
            SearchResult r = rest.post().uri("/search")
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(new SearchRequest(text, answers, k))
                    .retrieve()
                    .body(SearchResult.class);
            if (r == null) {
                throw new EngineUnavailableException("검색 엔진이 빈 응답을 보냈습니다", null);
            }
            return r;
        } catch (RestClientException e) {
            throw new EngineUnavailableException("검색 엔진에 연결할 수 없습니다", e);
        }
    }

    public boolean isUp() {
        try {
            rest.get().uri("/health").retrieve().toBodilessEntity();
            return true;
        } catch (RestClientException e) {
            return false;
        }
    }
}
