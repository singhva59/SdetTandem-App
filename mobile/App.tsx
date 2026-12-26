import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Modal,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { ResizeMode, Video } from "expo-av";
import * as SecureStore from "expo-secure-store";
import * as WebBrowser from "expo-web-browser";
import { ApiClient, Channel, Job, User } from "./src/api";

const DEFAULT_API_URL = process.env.EXPO_PUBLIC_API_URL || "http://10.0.2.2:8000";
const TOKEN_KEY = "sp_auth_token";
const API_URL_KEY = "sp_api_url";

type TabKey = "channels" | "studio" | "settings";

export default function App() {
  const [apiUrl, setApiUrl] = useState(DEFAULT_API_URL);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);

  const [authMode, setAuthMode] = useState<"signin" | "signup">("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authBusy, setAuthBusy] = useState(false);

  const [tab, setTab] = useState<TabKey>("studio");
  const [channels, setChannels] = useState<Channel[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedChannelId, setSelectedChannelId] = useState<number | null>(null);

  const [newTitle, setNewTitle] = useState("");
  const [newHandle, setNewHandle] = useState("");
  const [newNiche, setNewNiche] = useState("SDET, QA & AI Testing");
  const [newLang, setNewLang] = useState<"hinglish" | "english">("hinglish");
  const [newTime, setNewTime] = useState("17:00");

  const [topic, setTopic] = useState("");
  const [privacy, setPrivacy] = useState<"dry_run" | "unlisted" | "scheduled" | "public">("dry_run");
  const [mockAi, setMockAi] = useState(false);
  const [creatingJob, setCreatingJob] = useState(false);
  const [previewJob, setPreviewJob] = useState<Job | null>(null);

  const api = useMemo(() => new ApiClient(apiUrl, token), [apiUrl, token]);

  const refreshData = useCallback(async () => {
    if (!token) return;
    const [chRes, jobRes] = await Promise.all([api.listChannels(), api.listJobs()]);
    setChannels(chRes.channels);
    setJobs(jobRes.jobs);
    if (chRes.channels.length > 0 && !selectedChannelId) {
      setSelectedChannelId(chRes.channels[0].id);
    }
  }, [api, token, selectedChannelId]);

  useEffect(() => {
    (async () => {
      try {
        const savedUrl = await SecureStore.getItemAsync(API_URL_KEY);
        const savedToken = await SecureStore.getItemAsync(TOKEN_KEY);
        if (savedUrl) setApiUrl(savedUrl);
        if (savedToken) {
          const client = new ApiClient(savedUrl || DEFAULT_API_URL, savedToken);
          const me = await client.me();
          if (me.authenticated && me.user) {
            setToken(savedToken);
            setUser(me.user);
          }
        }
      } catch {
        // Ignore boot network errors; user can sign in or adjust API URL.
      } finally {
        setBooting(false);
      }
    })();
  }, []);

  useEffect(() => {
    if (!token) return;
    refreshData().catch(() => {});
    const timer = setInterval(() => {
      refreshData().catch(() => {});
    }, 5000);
    return () => clearInterval(timer);
  }, [token, refreshData]);

  const handleAuth = async () => {
    setAuthBusy(true);
    try {
      const res =
        authMode === "signin"
          ? await api.login(email, password)
          : await api.register(email, password, name);
      await SecureStore.setItemAsync(TOKEN_KEY, res.access_token);
      setToken(res.access_token);
      setUser(res.user);
    } catch (err: any) {
      Alert.alert("Authentication Error", err.message || "Failed to authenticate");
    } finally {
      setAuthBusy(false);
    }
  };

  const handleSignOut = async () => {
    await SecureStore.deleteItemAsync(TOKEN_KEY);
    setToken(null);
    setUser(null);
    setChannels([]);
    setJobs([]);
  };

  const handleDeleteAccount = () => {
    Alert.alert(
      "Delete Account",
      "This permanently deletes your account, channel configs, and YouTube tokens.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Delete",
          style: "destructive",
          onPress: async () => {
            try {
              await api.deleteAccount();
              await handleSignOut();
            } catch (err: any) {
              Alert.alert("Error", err.message);
            }
          },
        },
      ]
    );
  };

  const handleCreateChannel = async () => {
    if (!newTitle.trim()) return;
    try {
      const res = await api.createChannel({
        title: newTitle.trim(),
        handle: newHandle.trim(),
        niche: newNiche.trim(),
        language_mode: newLang,
        schedule_time_ist: newTime.trim() || "17:00",
      });
      setNewTitle("");
      setNewHandle("");
      setSelectedChannelId(res.channel.id);
      await refreshData();
    } catch (err: any) {
      Alert.alert("Channel Error", err.message);
    }
  };

  const handleConnectYouTube = async (channelId: number) => {
    try {
      const { auth_url } = await api.getYouTubeAuthUrl(channelId);
      await WebBrowser.openBrowserAsync(auth_url);
      await refreshData();
    } catch (err: any) {
      Alert.alert("YouTube OAuth Error", err.message);
    }
  };

  const handleCreateJob = async () => {
    if (!selectedChannelId) {
      Alert.alert("No Channel", "Create a channel in the Channels tab first.");
      return;
    }
    setCreatingJob(true);
    try {
      await api.createJob({
        channel_id: selectedChannelId,
        topic: topic.trim(),
        privacy_mode: privacy,
        mock_ai: mockAi,
      });
      setTopic("");
      await refreshData();
    } catch (err: any) {
      Alert.alert("Job Error", err.message);
    } finally {
      setCreatingJob(false);
    }
  };

  if (booting) {
    return (
      <SafeAreaView style={styles.centerScreen}>
        <StatusBar style="light" />
        <ActivityIndicator size="large" color="#38BDF8" />
      </SafeAreaView>
    );
  }

  if (!user) {
    return (
      <SafeAreaView style={styles.container}>
        <StatusBar style="light" />
        <ScrollView contentContainerStyle={styles.authWrap}>
          <View style={styles.card}>
            <Text style={styles.brandTitle}>Shorts Pipeline</Text>
            <Text style={styles.brandSub}>Create and auto-publish 9:16 YouTube Shorts.</Text>

            <View style={styles.tabRow}>
              <TouchableOpacity
                style={[styles.tabPill, authMode === "signin" && styles.tabPillActive]}
                onPress={() => setAuthMode("signin")}
              >
                <Text style={styles.tabPillText}>Sign In</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.tabPill, authMode === "signup" && styles.tabPillActive]}
                onPress={() => setAuthMode("signup")}
              >
                <Text style={styles.tabPillText}>Create Account</Text>
              </TouchableOpacity>
            </View>

            {authMode === "signup" && (
              <TextInput
                style={styles.input}
                placeholder="Full Name"
                placeholderTextColor="#6B7280"
                value={name}
                onChangeText={setName}
              />
            )}
            <TextInput
              style={styles.input}
              placeholder="you@company.com"
              placeholderTextColor="#6B7280"
              autoCapitalize="none"
              keyboardType="email-address"
              value={email}
              onChangeText={setEmail}
            />
            <TextInput
              style={styles.input}
              placeholder="Password (8+ chars)"
              placeholderTextColor="#6B7280"
              secureTextEntry
              value={password}
              onChangeText={setPassword}
            />

            <TouchableOpacity style={styles.primaryBtn} onPress={handleAuth} disabled={authBusy}>
              <Text style={styles.primaryBtnText}>
                {authBusy ? "Please wait..." : authMode === "signin" ? "Sign In" : "Create Account"}
              </Text>
            </TouchableOpacity>

            <Text style={styles.label}>Backend Server URL</Text>
            <TextInput
              style={styles.input}
              value={apiUrl}
              onChangeText={async (val) => {
                setApiUrl(val);
                await SecureStore.setItemAsync(API_URL_KEY, val);
              }}
              autoCapitalize="none"
            />
          </View>
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar style="light" />
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Shorts Pipeline</Text>
        <Text style={styles.headerSub}>{user.email}</Text>
      </View>

      <ScrollView style={styles.body} contentContainerStyle={{ paddingBottom: 32 }}>
        {tab === "studio" && (
          <>
            <View style={styles.card}>
              <Text style={styles.sectionTitle}>Generate New Short</Text>
              <Text style={styles.label}>Channel</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 10 }}>
                {channels.map((c) => (
                  <TouchableOpacity
                    key={c.id}
                    style={[styles.chip, selectedChannelId === c.id && styles.chipActive]}
                    onPress={() => setSelectedChannelId(c.id)}
                  >
                    <Text style={styles.chipText}>{c.title}</Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>

              <TextInput
                style={styles.input}
                placeholder="Topic (blank = auto-discover from feeds)"
                placeholderTextColor="#6B7280"
                value={topic}
                onChangeText={setTopic}
              />

              <Text style={styles.label}>Publish Mode</Text>
              <View style={styles.rowWrap}>
                {(["dry_run", "unlisted", "scheduled", "public"] as const).map((m) => (
                  <TouchableOpacity
                    key={m}
                    style={[styles.chip, privacy === m && styles.chipActive]}
                    onPress={() => setPrivacy(m)}
                  >
                    <Text style={styles.chipText}>{m}</Text>
                  </TouchableOpacity>
                ))}
              </View>

              {privacy === "dry_run" && (
                <View style={styles.switchRow}>
                  <Text style={styles.label}>Zero-API Mock Smoke Test</Text>
                  <Switch value={mockAi} onValueChange={setMockAi} />
                </View>
              )}

              <TouchableOpacity style={styles.primaryBtn} onPress={handleCreateJob} disabled={creatingJob}>
                <Text style={styles.primaryBtnText}>{creatingJob ? "Starting..." : "Run Pipeline"}</Text>
              </TouchableOpacity>
            </View>

            <Text style={[styles.sectionTitle, { marginTop: 16 }]}>Recent Jobs</Text>
            {jobs.map((j) => (
              <View key={j.id} style={styles.card}>
                <Text style={styles.jobTitle}>{j.youtube_title || j.topic || "Auto-Discover Short"}</Text>
                <Text style={styles.muted}>
                  Status: {j.status} ({j.current_stage} · {j.progress_pct}%) · Mode: {j.privacy_mode}
                </Text>
                {j.error_message ? <Text style={styles.errorText}>{j.error_message}</Text> : null}
                {j.status === "completed" && (
                  <TouchableOpacity style={styles.secondaryBtn} onPress={() => setPreviewJob(j)}>
                    <Text style={styles.secondaryBtnText}>Preview 9:16 Video</Text>
                  </TouchableOpacity>
                )}
              </View>
            ))}
          </>
        )}

        {tab === "channels" && (
          <>
            <View style={styles.card}>
              <Text style={styles.sectionTitle}>Add Channel</Text>
              <TextInput
                style={styles.input}
                placeholder="Channel Name (e.g. Sdet-Tanden)"
                placeholderTextColor="#6B7280"
                value={newTitle}
                onChangeText={setNewTitle}
              />
              <TextInput
                style={styles.input}
                placeholder="Handle (e.g. @sdetTanden)"
                placeholderTextColor="#6B7280"
                value={newHandle}
                onChangeText={setNewHandle}
              />
              <TextInput
                style={styles.input}
                placeholder="Niche"
                placeholderTextColor="#6B7280"
                value={newNiche}
                onChangeText={setNewNiche}
              />
              <View style={styles.rowWrap}>
                {(["hinglish", "english"] as const).map((l) => (
                  <TouchableOpacity
                    key={l}
                    style={[styles.chip, newLang === l && styles.chipActive]}
                    onPress={() => setNewLang(l)}
                  >
                    <Text style={styles.chipText}>{l}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <TextInput
                style={styles.input}
                placeholder="Daily Publish IST (e.g. 17:00)"
                placeholderTextColor="#6B7280"
                value={newTime}
                onChangeText={setNewTime}
              />
              <TouchableOpacity style={styles.primaryBtn} onPress={handleCreateChannel}>
                <Text style={styles.primaryBtnText}>Create Channel</Text>
              </TouchableOpacity>
            </View>

            {channels.map((c) => (
              <View key={c.id} style={styles.card}>
                <Text style={styles.jobTitle}>
                  {c.title} {c.handle ? `(${c.handle})` : ""}
                </Text>
                <Text style={styles.muted}>
                  {c.niche} · {c.language_mode} · {c.schedule_time_ist} IST
                </Text>
                <View style={styles.switchRow}>
                  <Text style={styles.label}>Auto-Publish Daily</Text>
                  <Switch
                    value={c.auto_publish_enabled}
                    onValueChange={async (val) => {
                      await api.toggleAutoPublish(c.id, val);
                      await refreshData();
                    }}
                  />
                </View>
                <TouchableOpacity style={styles.secondaryBtn} onPress={() => handleConnectYouTube(c.id)}>
                  <Text style={styles.secondaryBtnText}>
                    {c.youtube_connected ? "YouTube Connected (Reconnect)" : "Connect YouTube Channel"}
                  </Text>
                </TouchableOpacity>
              </View>
            ))}
          </>
        )}

        {tab === "settings" && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>Settings & Play Store Compliance</Text>
            <Text style={styles.label}>Backend Server URL</Text>
            <TextInput
              style={styles.input}
              value={apiUrl}
              onChangeText={async (val) => {
                setApiUrl(val);
                await SecureStore.setItemAsync(API_URL_KEY, val);
              }}
              autoCapitalize="none"
            />
            <TouchableOpacity
              style={styles.secondaryBtn}
              onPress={() => WebBrowser.openBrowserAsync(`${apiUrl.replace(/\/+$/, "")}/privacy`)}
            >
              <Text style={styles.secondaryBtnText}>View Privacy Policy</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.secondaryBtn} onPress={handleSignOut}>
              <Text style={styles.secondaryBtnText}>Sign Out</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.dangerBtn} onPress={handleDeleteAccount}>
              <Text style={styles.primaryBtnText}>Delete Account & All Data</Text>
            </TouchableOpacity>
          </View>
        )}
      </ScrollView>

      <View style={styles.navbar}>
        {(["studio", "channels", "settings"] as const).map((k) => (
          <TouchableOpacity key={k} style={styles.navItem} onPress={() => setTab(k)}>
            <Text style={[styles.navText, tab === k && styles.navTextActive]}>{k.toUpperCase()}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <Modal visible={previewJob !== null} animationType="slide" onRequestClose={() => setPreviewJob(null)}>
        <SafeAreaView style={styles.container}>
          <View style={styles.header}>
            <Text style={styles.headerTitle}>{previewJob?.youtube_title || "Short Preview"}</Text>
          </View>
          {previewJob && (
            <Video
              source={{ uri: api.videoUrl(previewJob.id) }}
              style={{ flex: 1, backgroundColor: "#000" }}
              useNativeControls
              resizeMode={ResizeMode.CONTAIN}
              shouldPlay
            />
          )}
          <TouchableOpacity style={[styles.primaryBtn, { margin: 16 }]} onPress={() => setPreviewJob(null)}>
            <Text style={styles.primaryBtnText}>Close Preview</Text>
          </TouchableOpacity>
        </SafeAreaView>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#090A0F" },
  centerScreen: { flex: 1, backgroundColor: "#090A0F", alignItems: "center", justifyContent: "center" },
  authWrap: { flexGrow: 1, justifyContent: "center", padding: 20 },
  header: { paddingHorizontal: 16, paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: "#1F2937" },
  headerTitle: { color: "#F9FAFB", fontSize: 18, fontWeight: "700" },
  headerSub: { color: "#9CA3AF", fontSize: 12, marginTop: 2 },
  body: { flex: 1, padding: 16 },
  card: { backgroundColor: "#111827", borderRadius: 14, padding: 16, marginBottom: 14, borderWidth: 1, borderColor: "#1F2937" },
  brandTitle: { color: "#F9FAFB", fontSize: 24, fontWeight: "700", textAlign: "center" },
  brandSub: { color: "#9CA3AF", fontSize: 13, textAlign: "center", marginTop: 6, marginBottom: 18 },
  tabRow: { flexDirection: "row", backgroundColor: "#0B0F19", borderRadius: 10, padding: 4, marginBottom: 14 },
  tabPill: { flex: 1, paddingVertical: 8, alignItems: "center", borderRadius: 8 },
  tabPillActive: { backgroundColor: "#1F2937" },
  tabPillText: { color: "#F9FAFB", fontWeight: "600", fontSize: 13 },
  sectionTitle: { color: "#F9FAFB", fontSize: 16, fontWeight: "700", marginBottom: 10 },
  label: { color: "#D1D5DB", fontSize: 13, marginBottom: 6, marginTop: 6 },
  input: {
    backgroundColor: "#0B0F19",
    color: "#F9FAFB",
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#374151",
    paddingHorizontal: 12,
    paddingVertical: 10,
    marginBottom: 10,
  },
  rowWrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 10 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 20, backgroundColor: "#1F2937", marginRight: 8 },
  chipActive: { backgroundColor: "#0284C7" },
  chipText: { color: "#F9FAFB", fontSize: 12, fontWeight: "600" },
  switchRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginVertical: 8 },
  primaryBtn: { backgroundColor: "#0284C7", borderRadius: 10, paddingVertical: 12, alignItems: "center", marginTop: 6 },
  primaryBtnText: { color: "#FFFFFF", fontWeight: "700", fontSize: 14 },
  secondaryBtn: { backgroundColor: "#1F2937", borderRadius: 10, paddingVertical: 10, alignItems: "center", marginTop: 10 },
  secondaryBtnText: { color: "#E5E7EB", fontWeight: "600", fontSize: 13 },
  dangerBtn: { backgroundColor: "#DC2626", borderRadius: 10, paddingVertical: 12, alignItems: "center", marginTop: 16 },
  jobTitle: { color: "#F9FAFB", fontWeight: "700", fontSize: 14, marginBottom: 4 },
  muted: { color: "#9CA3AF", fontSize: 12 },
  errorText: { color: "#F87171", fontSize: 12, marginTop: 6 },
  navbar: { flexDirection: "row", borderTopWidth: 1, borderTopColor: "#1F2937", backgroundColor: "#0B0F19" },
  navItem: { flex: 1, paddingVertical: 12, alignItems: "center" },
  navText: { color: "#6B7280", fontSize: 12, fontWeight: "700" },
  navTextActive: { color: "#38BDF8" },
});
