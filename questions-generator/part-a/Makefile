# Build the question bank on AWS Bedrock (gpt-oss-120b, Flex tier). Generated code runs locally.
#
#   make aws                          every skill of every track (aiml, sde, chemical, cbf)
#   make aws TRACK=chemical           one track
#   make aws SKILL=graph_traversal    one skill
#   make aws TRACK=cbf LIMIT=5        the first 5 skills of a track
#   make aws ARGS=--retry-failed      extra qgen flags, e.g. give failed slots a fresh start
#   make status                       progress and the model bill so far
#   make export                       rewrite out/ from everything built so far
#
# Reruns resume: approved items are kept and answered model calls come from the cache.
# `make aws` needs QGEN_LLM_API_KEY, from .env (copy .env.example) or the environment.

-include .env
export QGEN_LLM_API_KEY

TRACK ?=
SKILL ?=
LIMIT ?=
ARGS ?=
SELECT = $(if $(TRACK),--track $(TRACK)) $(if $(SKILL),--skill $(SKILL)) $(if $(LIMIT),--limit $(LIMIT))

BEDROCK = --llm openai \
	--base-url https://bedrock-runtime.ap-south-1.amazonaws.com/openai/v1 \
	--model openai.gpt-oss-120b-1:0 \
	--json-mode prompt \
	--service-tier flex \
	--sandbox local

.PHONY: aws status export

aws:
	@test -n "$$QGEN_LLM_API_KEY" || { echo "QGEN_LLM_API_KEY is not set: put it in .env (see .env.example)"; exit 1; }
	uv run qgen build $(SELECT) $(BEDROCK) $(ARGS)

status:
	uv run qgen status --price-in 0.075 --price-out 0.30

export:
	uv run qgen export
