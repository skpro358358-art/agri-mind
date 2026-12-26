// State dropdown for the Markets tab: a large button showing the chosen state; tapping it opens the list of
// every state that has reporting markets (with how many), searchable by name.
import { useState } from "react";
import { FlatList, Modal, Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { C, useAsync } from "./ui";

export type StateRow = { code: string; name: string; markets?: number };

export function useStates() {
  return useAsync(() => api.states().then((r) => r.data), []);
}

export function StatePicker({ value, onChange }: { value: string; onChange: (code: string) => void }) {
  const { t } = useSession();
  const states = useStates();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const all = (states.data ?? []) as StateRow[];
  const current = all.find((s) => s.code === value);
  const shown = all.filter((s) => !q.trim() || s.name.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <View>
      <Pressable onPress={() => setOpen(true)} accessibilityRole="button" accessibilityLabel={t("chooseState")} style={s.button}>
        <Text style={s.label}>{t("state")}</Text>
        <Text style={s.value}>{current?.name ?? value} ▾</Text>
      </Pressable>
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <Pressable style={s.backdrop} onPress={() => setOpen(false)}>
          <Pressable style={s.sheet} onPress={() => undefined}>
            <Text style={s.title}>{t("chooseState")}</Text>
            <TextInput value={q} onChangeText={setQ} placeholder={t("chooseState")} style={s.search} />
            <FlatList data={shown} keyExtractor={(x) => x.code} style={{ maxHeight: 440 }}
              renderItem={({ item }) => (
                <Pressable onPress={() => { onChange(item.code); setOpen(false); setQ(""); }}
                  style={[s.row, item.code === value && { backgroundColor: C.greenSoft }]}>
                  <Text style={s.rowName}>{item.code === value ? "✓ " : ""}{item.name}</Text>
                  {item.markets != null ? <Text style={s.rowCount}>{t("nMarkets", { n: item.markets })}</Text> : null}
                </Pressable>
              )} />
            <Pressable onPress={() => setOpen(false)} style={s.close}><Text style={s.closeText}>{t("cancel")}</Text></Pressable>
          </Pressable>
        </Pressable>
      </Modal>
    </View>
  );
}

const s = StyleSheet.create({
  button: { borderWidth: 2, borderColor: C.line, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 10, backgroundColor: "#fff" },
  label: { fontSize: 14, color: C.muted },
  value: { fontSize: 20, fontWeight: "700", color: C.ink },
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.4)", justifyContent: "center", padding: 20 },
  sheet: { backgroundColor: "#fff", borderRadius: 16, padding: 16, maxWidth: 520, width: "100%", alignSelf: "center" },
  title: { fontSize: 22, fontWeight: "800", color: C.ink, marginBottom: 8 },
  search: { fontSize: 18, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 12, marginBottom: 8 },
  row: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 12, paddingHorizontal: 8, borderRadius: 8 },
  rowName: { fontSize: 18, color: C.ink, fontWeight: "600" },
  rowCount: { fontSize: 15, color: C.muted },
  close: { marginTop: 8, padding: 12, alignItems: "center" },
  closeText: { fontSize: 18, color: C.green, fontWeight: "700" },
});
