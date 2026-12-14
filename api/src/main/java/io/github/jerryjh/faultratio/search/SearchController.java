package io.github.jerryjh.faultratio.search;

import jakarta.validation.Valid;

import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import io.github.jerryjh.faultratio.search.SearchDtos.AnswerRequest;
import io.github.jerryjh.faultratio.search.SearchDtos.SearchRequest;
import io.github.jerryjh.faultratio.search.SearchDtos.SearchResponse;

@RestController
@RequestMapping("/api/search")
public class SearchController {

    private final SearchService service;

    public SearchController(SearchService service) {
        this.service = service;
    }

    @PostMapping
    public SearchResponse search(@Valid @RequestBody SearchRequest req) {
        return service.start(req.text());
    }

    @PostMapping("/{sessionId}/answer")
    public SearchResponse answer(@PathVariable String sessionId, @Valid @RequestBody AnswerRequest req) {
        return service.answer(sessionId, req.attr(), req.value());
    }
}
