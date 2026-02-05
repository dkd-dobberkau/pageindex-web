"""Tree Search Logik für PageIndex"""

import json
import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def load_tree(json_path: str) -> dict:
    with open(json_path, "r") as f:
        return json.load(f)


def create_node_mapping(tree: dict) -> dict:
    """Erstellt ein Mapping von node_id zu node für schnellen Zugriff"""
    node_map = {}

    def traverse(nodes):
        for node in nodes:
            if "node_id" in node:
                node_map[node["node_id"]] = node
            if "nodes" in node:
                traverse(node["nodes"])

    traverse(tree["structure"])
    return node_map


def tree_to_simplified(tree: dict) -> list:
    """Vereinfacht den Baum für den LLM-Prompt"""
    def simplify_node(node):
        simplified = {
            "node_id": node.get("node_id"),
            "title": node.get("title"),
            "pages": f"{node.get('start_index')}-{node.get('end_index')}",
            "summary": node.get("summary", "")[:300] + "..." if len(node.get("summary", "")) > 300 else node.get("summary", "")
        }
        if "nodes" in node:
            simplified["nodes"] = [simplify_node(n) for n in node["nodes"]]
        return simplified

    return [simplify_node(n) for n in tree["structure"]]


def get_tree_overview(tree: dict) -> str:
    """Gibt eine kurze Übersicht der Top-Level-Knoten zurück"""
    titles = [node.get("title", "Unbekannt") for node in tree["structure"]]
    return " → ".join(titles[:5]) + ("..." if len(titles) > 5 else "")


def tree_search(query: str, tree: dict) -> dict:
    """Führt Tree Search mit LLM durch"""
    simplified_tree = tree_to_simplified(tree)

    prompt = f"""Du bekommst eine Frage und die Baumstruktur eines Dokuments.
Jeder Knoten enthält eine node_id, Titel, Seitenbereich und Zusammenfassung.
Finde alle Knoten, die wahrscheinlich die Antwort auf die Frage enthalten.

Frage: {query}

Dokumentstruktur:
{json.dumps(simplified_tree, indent=2, ensure_ascii=False)}

Antworte im folgenden JSON-Format:
{{
    "thinking": "<Dein Denkprozess, welche Knoten relevant sind>",
    "node_list": ["node_id_1", "node_id_2", ...]
}}
Gib nur das JSON zurück, nichts anderes."""

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        response_format={"type": "json_object"}
    )

    return json.loads(response.choices[0].message.content)


def generate_answer(query: str, context: str) -> str:
    """Generiert Antwort basierend auf dem Kontext"""
    prompt = f"""Beantworte die Frage basierend auf dem Kontext:

Frage: {query}

Kontext:
{context}

Gib eine klare, präzise Antwort basierend nur auf dem bereitgestellten Kontext."""

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )

    return response.choices[0].message.content


def search_and_answer(query: str, tree: dict) -> dict:
    """Kombiniert Tree Search und Antwort-Generierung"""
    node_map = create_node_mapping(tree)

    # Tree Search
    search_result = tree_search(query, tree)

    # Kontext aus Knoten extrahieren
    context_parts = []
    found_nodes = []
    for node_id in search_result.get("node_list", []):
        if node_id in node_map:
            node = node_map[node_id]
            found_nodes.append({
                "node_id": node_id,
                "title": node.get("title"),
                "pages": f"{node.get('start_index')}-{node.get('end_index')}"
            })
            context_parts.append(
                f"## {node['title']} (Seiten {node.get('start_index')}-{node.get('end_index')})\n"
                f"{node.get('summary', '')}"
            )

    context = "\n\n".join(context_parts)

    # Antwort generieren
    answer = generate_answer(query, context) if context else "Keine relevanten Abschnitte gefunden."

    return {
        "thinking": search_result.get("thinking", ""),
        "nodes": found_nodes,
        "answer": answer
    }
