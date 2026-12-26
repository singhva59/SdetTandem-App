import React, { useEffect, useState } from "react";
import { Modal, Platform, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";

const NO_OUTLINE: any =
  Platform.OS === "web" ? { outlineStyle: "none", outlineWidth: 0, boxShadow: "none" } : {};

export type TimePickerTheme = {
  card: string;
  surface: string;
  border: string;
  text: string;
  subtext: string;
  accent: string;
  chipBg: string;
  infoBg: string;
  danger: string;
};

type Props = {
  visible: boolean;
  value24: string; // "HH:MM"
  theme: TimePickerTheme;
  onCancel: () => void;
  onConfirm: (value24: string) => void;
};

export function format24To12(value24: string): string {
  const [hStr, mStr] = (value24 || "17:00").split(":");
  const h24 = Math.min(23, Math.max(0, parseInt(hStr || "17", 10) || 0));
  const min = Math.min(59, Math.max(0, parseInt(mStr || "0", 10) || 0));
  const period = h24 >= 12 ? "PM" : "AM";
  const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
  return `${String(h12).padStart(2, "0")}:${String(min).padStart(2, "0")} ${period}`;
}

export function TimePickerModal({ visible, value24, theme, onCancel, onConfirm }: Props) {
  const [hourText, setHourText] = useState("05");
  const [minuteText, setMinuteText] = useState("00");
  const [period, setPeriod] = useState<"AM" | "PM">("PM");
  const [activeBox, setActiveBox] = useState<"hour" | "minute">("hour");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!visible) return;
    const [hStr, mStr] = (value24 || "17:00").split(":");
    const h24 = Math.min(23, Math.max(0, parseInt(hStr || "17", 10) || 0));
    const min = Math.min(59, Math.max(0, parseInt(mStr || "0", 10) || 0));
    const p: "AM" | "PM" = h24 >= 12 ? "PM" : "AM";
    const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
    setHourText(String(h12).padStart(2, "0"));
    setMinuteText(String(min).padStart(2, "0"));
    setPeriod(p);
    setError(null);
  }, [visible, value24]);

  const handleOk = () => {
    const h = parseInt(hourText, 10);
    const m = parseInt(minuteText, 10);
    if (Number.isNaN(h) || h < 1 || h > 12) {
      setError("Hour must be between 01 and 12.");
      return;
    }
    if (Number.isNaN(m) || m < 0 || m > 59) {
      setError("Minute must be between 00 and 59.");
      return;
    }
    let h24 = h % 12;
    if (period === "PM") h24 += 12;
    onConfirm(`${String(h24).padStart(2, "0")}:${String(m).padStart(2, "0")}`);
  };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onCancel}>
      <View style={styles.backdrop}>
        <View style={[styles.dialog, { backgroundColor: theme.card, borderColor: theme.border }]}>
          <Text style={[styles.title, { color: theme.subtext }]}>Enter time</Text>

          <View style={styles.row}>
            <View style={styles.col}>
              <TextInput
                style={[
                  styles.timeBox,
                  NO_OUTLINE,
                  {
                    backgroundColor: activeBox === "hour" ? theme.infoBg : theme.surface,
                    borderColor: activeBox === "hour" ? theme.accent : theme.border,
                    color: theme.text,
                  },
                ]}
                value={hourText}
                onChangeText={(t) => {
                  setHourText(t.replace(/[^0-9]/g, "").slice(0, 2));
                  setError(null);
                }}
                onFocus={() => setActiveBox("hour")}
                keyboardType="number-pad"
                maxLength={2}
                selectTextOnFocus
                textAlign="center"
              />
              <Text style={[styles.subLabel, { color: theme.subtext }]}>Hour</Text>
            </View>

            <Text style={[styles.colon, { color: theme.text }]}>:</Text>

            <View style={styles.col}>
              <TextInput
                style={[
                  styles.timeBox,
                  NO_OUTLINE,
                  {
                    backgroundColor: activeBox === "minute" ? theme.infoBg : theme.surface,
                    borderColor: activeBox === "minute" ? theme.accent : theme.border,
                    color: theme.text,
                  },
                ]}
                value={minuteText}
                onChangeText={(t) => {
                  setMinuteText(t.replace(/[^0-9]/g, "").slice(0, 2));
                  setError(null);
                }}
                onFocus={() => setActiveBox("minute")}
                keyboardType="number-pad"
                maxLength={2}
                selectTextOnFocus
                textAlign="center"
              />
              <Text style={[styles.subLabel, { color: theme.subtext }]}>Minute</Text>
            </View>

            <View style={[styles.ampmCol, { borderColor: theme.border }]}>
              {(["AM", "PM"] as const).map((p, idx) => {
                const active = period === p;
                return (
                  <TouchableOpacity
                    key={p}
                    style={[
                      styles.ampmBtn,
                      idx === 0 && { borderBottomWidth: 1, borderBottomColor: theme.border },
                      { backgroundColor: active ? theme.accent : theme.surface },
                    ]}
                    onPress={() => setPeriod(p)}
                  >
                    <Text style={{ color: active ? "#FFFFFF" : theme.text, fontWeight: "800", fontSize: 13 }}>
                      {p}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
          </View>

          {error ? <Text style={[styles.errText, { color: theme.danger }]}>{error}</Text> : null}

          <View style={styles.footer}>
            <Ionicons name="time-outline" size={20} color={theme.subtext} />
            <View style={styles.actions}>
              <TouchableOpacity onPress={onCancel} style={styles.actionBtn}>
                <Text style={{ color: theme.subtext, fontWeight: "700", fontSize: 14 }}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={handleOk} style={[styles.okBtn, { backgroundColor: theme.accent }]}>
                <Text style={{ color: "#FFFFFF", fontWeight: "800", fontSize: 14 }}>OK</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.65)",
    justifyContent: "center",
    alignItems: "center",
    padding: 20,
  },
  dialog: {
    width: "100%",
    maxWidth: 340,
    borderRadius: 24,
    borderWidth: 1.5,
    padding: 22,
  },
  title: { fontSize: 13, fontWeight: "700", marginBottom: 16 },
  row: { flexDirection: "row", alignItems: "flex-start", justifyContent: "center" },
  col: { alignItems: "center" },
  timeBox: {
    width: 88,
    height: 74,
    borderRadius: 14,
    borderWidth: 2,
    fontSize: 36,
    fontWeight: "800",
  },
  subLabel: { fontSize: 12, fontWeight: "600", marginTop: 6 },
  colon: { fontSize: 36, fontWeight: "800", marginHorizontal: 8, marginTop: 12 },
  ampmCol: {
    marginLeft: 12,
    height: 74,
    width: 54,
    borderRadius: 12,
    borderWidth: 1.5,
    overflow: "hidden",
  },
  ampmBtn: { flex: 1, alignItems: "center", justifyContent: "center" },
  errText: { fontSize: 12, fontWeight: "600", textAlign: "center", marginTop: 10 },
  footer: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginTop: 22,
  },
  actions: { flexDirection: "row", alignItems: "center", gap: 10 },
  actionBtn: { paddingHorizontal: 14, paddingVertical: 8 },
  okBtn: { paddingHorizontal: 18, paddingVertical: 9, borderRadius: 10 },
});
