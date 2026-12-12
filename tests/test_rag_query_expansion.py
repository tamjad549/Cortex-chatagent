from types import SimpleNamespace

from src import rag


class _FakeCollection:
    def count(self):
        return 1


class _FakeStore:
    def __init__(self, expected_query, document):
        self._collection = _FakeCollection()
        self.expected_query = expected_query
        self.document = document
        self.queries = []

    def similarity_search(self, query, k=3):
        self.queries.append(query)
        return [self.document] if query == self.expected_query else []


class _FakeLLM:
    def __init__(self, content):
        self.content = content
        self.inputs = None

    def __ror__(self, _prompt):
        return self

    def invoke(self, inputs):
        self.inputs = inputs
        return SimpleNamespace(content=self.content)

    def __call__(self, inputs):
        self.inputs = inputs
        return SimpleNamespace(content=self.content)


def test_english_query_uses_existing_retrieval_without_expansion(monkeypatch):
    question = "What courses does Cortex AI Academy offer?"
    document = SimpleNamespace(
        page_content="Cortex AI Academy offers Python, machine learning, deep learning, and GenAI courses.",
        metadata={"source": "courses.md"},
    )
    store = _FakeStore(question, document)
    monkeypatch.setattr(rag, "get_store", lambda: store)

    result = rag.retrieve(question)

    assert result == [document]
    assert store.queries == [question]


def test_roman_urdu_query_expands_for_search_and_stays_original_for_answer(monkeypatch):
    question = "Cortex AI Academy ke courses kya hain?"
    expanded_query = "What courses does Cortex AI Academy offer?"
    document = SimpleNamespace(
        page_content="Cortex AI Academy offers Python, machine learning, deep learning, and GenAI courses.",
        metadata={"source": "courses.md"},
    )
    store = _FakeStore(expanded_query, document)
    query_llm = _FakeLLM(expanded_query)
    answer_llm = _FakeLLM("The academy offers Python, machine learning, deep learning, and GenAI courses.")
    llms = iter([query_llm, answer_llm])
    monkeypatch.setattr(rag, "get_store", lambda: store)
    monkeypatch.setattr(rag, "get_llm", lambda: next(llms))

    result = rag.answer_question(question)

    assert store.queries == [expanded_query]
    assert query_llm.inputs[-1].content == question
    assert any(message.content == question for message in answer_llm.inputs.to_messages())
    assert result["found"] is True
    assert result["sources"] == ["courses.md"]
