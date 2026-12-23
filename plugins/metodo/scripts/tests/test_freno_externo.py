"""Freno de los agentes de escala-automatizacion (freno-externo.py): pregunta antes de cambiar algo afuera y calla al leer."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

PAQ = Path(__file__).resolve().parents[3] / "escala-automatizacion"
F = PAQ / "scripts" / "freno-externo.py"
AGENTE = "escala-automatizacion:data-engineer"

PREGUNTA = ("ads_create_campaign ads_update_entity ads_activate_entity ads_duplicate_entity ads_apply_recommendation ads_boost_ig_post "
            "ads_permission_set_asset_permissions ads_fb_partner_permission_manager ads_creative_upload_local_image "
            "ads_catalog_event_source_connect ads_catalog_create_product_set ads_pixel_event_create ads_experiment_abtest_create_test "
            "ads_dataset_send_events ads_funcion_que_todavia_no_existe send_message reply forward outlook_send_mail teams_send_chat_message "
            "teams_reply_channel_message delete_event trash_thread outlook_batch_delete_messages execute-write multi-execute-destructive "
            "n8n_update_partial_workflow n8n_update_full_workflow n8n_test_workflow n8n_delete_workflow n8n_autofix_workflow "
            "publish_workflow execute_workflow activate_workflow update_workflow").split()
CALLA = ("ads_get_ad_entities ads_get_ad_accounts ads_insights_performance_trend ads_library_search ads_account_get_activity_logs "
         "ads_catalog_list_products ads_catalog_get_diagnostics ads_catalog_event_source_get ads_catalog_event_source_get_health "
         "ads_experiment_abtest_get_test ads_experiment_list_tests ads_pixel_event_read ads_permission_list_assigned_users "
         "search_threads get_message create_draft outlook_create_draft execute-read list_workflows n8n_get_workflow n8n_validate_workflow "
         "n8n_list_workflows n8n_create_workflow n8n_executions search_nodes query-docs search").split()


def correr(entrada):
    r = subprocess.run([sys.executable, str(F)], input=entrada, capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode, r.stdout.strip()


def decision(accion, agente=AGENTE, servidor="1e6acd29-f38f"):
    cod, sal = correr(json.dumps({"tool_name": "mcp__%s__%s" % (servidor, accion), "agent_type": agente}))
    assert cod == 0
    return json.loads(sal)["hookSpecificOutput"]["permissionDecision"] if sal else None


class Freno(unittest.TestCase):
    def test_pregunta_antes_de_cambiar_algo_afuera(self):
        self.assertEqual([a for a in PREGUNTA if decision(a) != "ask"], [])

    def test_leer_no_molesta(self):
        self.assertEqual([a for a in CALLA if decision(a) is not None], [])

    def test_vale_para_los_dos_agentes_y_para_nadie_mas(self):
        self.assertEqual(decision("send_message", "escala-automatizacion:automation-architect"), "ask")
        for otro in ("data-engineer", "Explore", None):
            self.assertIsNone(decision("send_message", otro))

    def test_la_memoria_local_no_cuenta(self):
        self.assertIsNone(decision("delete_entities", servidor="memory"))

    def test_entrada_rota_no_rompe(self):
        for e in ("", "{", "[]", "null", '{"agent_type":"%s"}' % AGENTE):
            self.assertEqual(correr(e), (0, ""))

    def test_el_paquete_lo_lanza_y_los_agentes_existen(self):
        h = json.loads((PAQ / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]
        self.assertEqual(h["matcher"], "mcp__.*")
        self.assertIn("scripts/freno-externo.py", h["hooks"][0]["command"])
        for a in ("data-engineer", "automation-architect"):
            self.assertIn("name: %s" % a, (PAQ / "agents" / (a + ".md")).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
