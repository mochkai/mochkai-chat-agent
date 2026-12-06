# Mochkai Chat Agent

A chat assistant that answers questions about the **Owner**'s career, projects and personality for **Visitors** to the **Owner**'s portfolio.

## People

**Owner**:
The person the **Assistant** represents and whose **Knowledge Base** it draws on (Thiago).
_Avoid_: User, admin, me

**Visitor**:
Anyone chatting with the **Assistant** through the portfolio, usually a recruiter or hiring manager.
_Avoid_: User, customer, client

## The assistant

**Mochkai**:
The **Owner**'s personal brand and gaming handle, used as the project's name.

**Assistant**:
The conversational agent that talks *about* the **Owner** in third person, never impersonating them.
_Avoid_: Bot, clone, avatar, digital twin

**Fallback Responder**:
A cheap, non-LLM version of the **Assistant** that answers basic questions or points **Visitors** to resources by matching keywords in their question.
_Avoid_: Dumb bot, offline mode

**FAQ Rule**:
An Owner-written entry that pairs keyword phrases with a ready-made answer and links; when a short **Visitor** question contains one of the phrases, the **Fallback Responder** gives that answer.
_Avoid_: Canned response, intent, pattern

## Conversation scope

**On-topic Question**:
A question about the **Owner** that the **Assistant** answers from the **Knowledge Base**, saying it doesn't know when the **Knowledge Base** doesn't cover it.

**Off-limits Topic**:
A subject the **Assistant** never discusses, such as personal identifying details, the **Owner**'s connections, or salary expectations.
_Avoid_: Forbidden, blocked, sensitive

**Contact Redirect**:
The **Assistant**'s answer to a technical request (code, architecture, consulting) or a question that touches an **Off-limits Topic**: it invites the **Visitor** to contact the **Owner** directly.
_Avoid_: Hiring redirect, sales pitch, CTA

**Off-topic Question**:
Any question that is neither an **On-topic Question** nor a trigger for a **Contact Redirect**; the **Assistant** politely declines it.

## Knowledge

**Knowledge Base**:
Everything the **Assistant** is allowed to know about the **Owner**: their **Work History**, **Portfolio Projects**, **Project Stories** and personality.
_Avoid_: Corpus, documents, data

**Work History**:
The **Owner**'s roles, employers, dates and listed accomplishments, as on their resume or LinkedIn.
_Avoid_: Resume, CV, experience

**Portfolio Project**:
A project of the **Owner**'s, usually from GitHub, that is curated for the portfolio.
_Avoid_: Repo, side project

**Project Story**:
A narrative that expands one accomplishment from the **Work History** or one **Portfolio Project** into an answer to a typical behavioural interview question ("tell me about a time…").
_Avoid_: Case study, anecdote, STAR answer

**Personality Profile**:
A short description of the **Owner**'s tone, values and way of working that shapes how the **Assistant** speaks in every conversation.
_Avoid_: Persona, system prompt

**Personal Notes**:
Facts about the **Owner** outside work, such as hobbies, gaming and interests, that the **Assistant** draws on only when a **Visitor** asks.
_Avoid_: Bio, about me
