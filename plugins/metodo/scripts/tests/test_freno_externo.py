"""Freno de los agentes de escala-automatizacion (freno-externo.py): pregunta antes de cambiar algo afuera y calla al leer."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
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
            "publish_workflow execute_workflow activate_workflow update_workflow unpublish_workflow archive_workflow restore_workflow_version "
            "call_agent install_community_node n8n_manage_credentials buy_domain create_or_transfer_domain create_deployment request_promote "
            "request_rollback start_rolling_release replace_domain_dns_records edit_project_env put_firewall_config pause_project "
            "run_session_command respond_to_event outlook_respond_to_event create_event update_event outlook_set_vacation teams_create_chat "
            "outlook_create_filter share_file request_access update_file sharepoint_move_item API-patch-page API-update-a-block "
            "API-create-a-comment API-delete-a-block execute multi-execute call-actor scenarios_run scenarios_update create_campaign "
            "updateCampaign VPS_restartVirtualMachineV1 get_or_create_drive append_values insert_dimension assign_alias find_and_replace "
            "findReplace findOneAndUpdate check_out push_files label_message finalize_invoice drop_table submit_form refund_payment "
            "notas_editar notas_crear").split()
CALLA = ("ads_get_ad_entities ads_get_ad_accounts ads_insights_performance_trend ads_library_search ads_account_get_activity_logs "
         "ads_catalog_list_products ads_catalog_get_diagnostics ads_catalog_event_source_get ads_catalog_event_source_get_health "
         "ads_experiment_abtest_get_test ads_experiment_list_tests ads_pixel_event_read ads_permission_list_assigned_users "
         "search_threads get_message create_draft outlook_create_draft execute-read list_workflows n8n_get_workflow n8n_validate_workflow "
         "n8n_list_workflows n8n_create_workflow n8n_executions search_nodes query-docs search outlook_create_reply_draft "
         "outlook_create_reply_all_draft API-post-search API-retrieve-a-page list_events search_files read_file_content "
         "list_users_and_groups list_labels notas_listar notas_leer check_domain").split()


def correr(entrada):
    r = subprocess.run([sys.executable, str(F)], input=entrada, capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode, r.stdout.strip()


def decision(accion, agente=AGENTE, servidor="1e6acd29-f38f", **entrada):
    cod, sal = correr(json.dumps({"tool_name": "mcp__%s__%s" % (servidor, accion), "agent_type": agente, "tool_input": entrada}))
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
        self.assertIn("scripts/freno-externo.sh", h["hooks"][0]["command"])
        for a in ("data-engineer", "automation-architect"):
            self.assertIn("name: %s" % a, (PAQ / "agents" / (a + ".md")).read_text(encoding="utf-8"))

    def test_mira_tambien_lo_que_se_le_pide(self):
        self.assertEqual(decision("n8n_executions", action="delete"), "ask")
        self.assertEqual(decision("n8n_workflow_versions", mode="rollback"), "ask")
        self.assertIsNone(decision("n8n_manage_datatable", action="list"))
        self.assertEqual(decision("n8n_manage_datatable", action="insertRows"), "ask")
        self.assertIsNone(decision("n8n_manage_datatable", action="getRows"))
        self.assertEqual(decision("n8n_evaluations", action="run"), "ask")
        for a in ("list_runs", "get_run"):
            self.assertIsNone(decision("n8n_evaluations", action=a), a)

    def test_una_accion_que_empieza_leyendo_y_termina_cambiando_pregunta(self):
        for h, a in (("manage_records", "findOneAndUpdate"), ("n8n_manage_datatable", "findReplace"), ("manage_booking", "check_out")):
            self.assertEqual(decision(h, action=a), "ask", a)

    def test_un_filtro_en_una_lectura_no_molesta(self):
        for h, e in (("list_customers", {"mode": "test"}), ("get_payment", {"mode": "test"}), ("search_logs", {"action": "create"}),
                     ("create_draft", {"mode": "reply"})):
            self.assertIsNone(decision(h, **e), h)

    def test_un_dato_de_mas_no_apaga_el_freno(self):
        for k in ("action", "mode", "operation"):
            self.assertEqual(decision("send_message", **{k: "list"}), "ask", k)

    def test_una_comilla_tipografica_no_apaga_el_freno_en_windows(self):
        e = json.dumps({"tool_name": "mcp__x__send_message", "agent_type": AGENTE, "tool_input": {"t": "\u201cÁ Í\u201d"}}, ensure_ascii=False)
        r = subprocess.run([sys.executable, str(F)], input=e.encode("utf-8"), capture_output=True, timeout=60,
                           env=dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0"))
        self.assertIn(b'"ask"', r.stdout)


@unittest.skipIf(os.name == "nt", "el lanzador en Windows lo corre Git Bash; acá se prueba con bash del sistema")
class Lanzador(unittest.TestCase):
    def lanzar(self, entrada, path=None):
        r = subprocess.run(["/bin/bash", str(PAQ / "scripts" / "freno-externo.sh")], input=entrada, capture_output=True, text=True,
                           encoding="utf-8", timeout=60, env=dict(os.environ, PATH=path or os.environ["PATH"]))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_pregunta_dentro_del_agente_y_calla_afuera(self):
        e = {"tool_name": "mcp__x__send_message", "agent_type": AGENTE}
        self.assertIn('"ask"', self.lanzar(json.dumps(e)))
        self.assertIn('"ask"', self.lanzar(json.dumps(e, separators=(",", ":"))))
        self.assertEqual(self.lanzar(json.dumps(dict(e, tool_name="mcp__x__get_message"))), "")
        self.assertEqual(self.lanzar(json.dumps(dict(e, agent_type="Explore"))), "")
        self.assertEqual(self.lanzar(""), "")

    def test_sin_python_pregunta_igual_y_solo_en_esos_agentes(self):
        with tempfile.TemporaryDirectory() as d:
            for p in ("cat", "dirname", "uname"):
                os.symlink(shutil.which(p), os.path.join(d, p))
            e = {"tool_name": "mcp__x__send_message", "agent_type": AGENTE}
            self.assertIn("falta Python", json.loads(self.lanzar(json.dumps(e), d))["hookSpecificOutput"]["permissionDecisionReason"])
            self.assertEqual(self.lanzar(json.dumps(dict(e, agent_type="Explore")), d), "")


if __name__ == "__main__":
    unittest.main()
