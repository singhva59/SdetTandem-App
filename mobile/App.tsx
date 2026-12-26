import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  ImageBackground,
  Modal,
  Pressable,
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
import * as WebBrowser from "expo-web-browser";
import { ApiClient, Channel, Job, User } from "./src/api";
import { deleteStoredItem, getStoredItem, setStoredItem } from "./src/storage";
import { validateEmail, validatePassword } from "./src/validation";

const BG_DARK = require("./assets/bg-dark.jpg");
const BG_LIGHT = require("./assets/bg-light.jpg");

const PUBLISH_HINTS: Record<"dry_run" | "unlisted" | "scheduled" | "public" | "mock_ai", string> = {
  dry_run: "Renders video & runs QA locally without uploading to YouTube.",
  unlisted: "Uploads to YouTube as Unlisted (only people with the link can view).",
  scheduled: "Uploads to YouTube and auto-publishes at your channel's scheduled IST time.",
  public: "Uploads and publishes immediately to everyone on YouTube.",
  mock_ai: "Tests the full render & QA flow with sample assets—0 AI/YouTube API credits used.",
};

const DEFAULT_API_URL = process.env.EXPO_PUBLIC_API_URL || "http://10.0.2.2:8000";
const TOKEN_KEY = "sp_auth_token";
const API_URL_KEY = "sp_api_url";
const THEME_KEY = "sp_theme_mode";

type TabKey = "channels" | "studio" | "settings";
type ThemeMode = "dark" | "light";

const THEMES = {
  dark: {
    bg: "#09090F",
    card: "#131422",
    surface: "#0B0C14",
    border: "#2D2F45",
    stickerBorder: "#A855F7",
    text: "#F9FAFB",
    subtext: "#A1A1AA",
    accent: "#8B5CF6",
    accentSecondary: "#EC4899",
    chipBg: "#1E2035",
    danger: "#EF4444",
    success: "#22C55E",
    errorBg: "rgba(239, 68, 68, 0.14)",
  },
  light: {
    bg: "#FFFDF7",
    card: "#FFFFFF",
    surface: "#F3F4F6",
    border: "#18181B",
    stickerBorder: "#18181B",
    text: "#111827",
    subtext: "#4B5563",
    accent: "#7C3AED",
    accentSecondary: "#DB2777",
    chipBg: "#EDE9FE",
    danger: "#DC2626",
    success: "#16A34A",
    errorBg: "rgba(220, 38, 38, 0.10)",
  },
};

const STICKERS = [
  { label: "🎬 9:16 AUTO-PILOT", bg: "#8B5CF6", fg: "#FFFFFF", rotate: "-2deg" },
  { label: "⚡ AI VOICE + CAPTIONS", bg: "#EC4899", fg: "#FFFFFF", rotate: "2deg" },
  { label: "🔥 ZERO EDITING", bg: "#FACC15", fg: "#111827", rotate: "-1.5deg" },
  { label: "🚀 5 PM DAILY DROP", bg: "#06B6D4", fg: "#09090F", rotate: "1.5deg" },
];

export default function App() {
  const [themeMode, setThemeMode] = useState<ThemeMode>("dark");
  const theme = THEMES[themeMode];

  const [apiUrl, setApiUrl] = useState(DEFAULT_API_URL);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);

  const [authMode, setAuthMode] = useState<"signin" | "signup">("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [touchedEmail, setTouchedEmail] = useState(false);
  const [touchedPassword, setTouchedPassword] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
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
  const [hoveredHint, setHoveredHint] = useState<keyof typeof PUBLISH_HINTS | null>(null);

  const api = useMemo(() => new ApiClient(apiUrl, token), [apiUrl, token]);

  const emailError = useMemo(() => (touchedEmail ? validateEmail(email) : null), [email, touchedEmail]);
  const passwordError = useMemo(
    () => (touchedPassword ? validatePassword(password) : null),
    [password, touchedPassword]
  );

  const selectedChannel = useMemo(
    () => channels.find((c) => c.id === selectedChannelId) || channels[0] || null,
    [channels, selectedChannelId]
  );
  const headerIdentity =
    user?.name?.trim() ||
    selectedChannel?.title?.trim() ||
    selectedChannel?.handle?.trim() ||
    user?.email ||
    "";

  const toggleTheme = async () => {
    const next: ThemeMode = themeMode === "dark" ? "light" : "dark";
    setThemeMode(next);
    await setStoredItem(THEME_KEY, next);
  };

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
        const savedTheme = await getStoredItem(THEME_KEY);
        if (savedTheme === "dark" || savedTheme === "light") setThemeMode(savedTheme);
        const savedUrl = await getStoredItem(API_URL_KEY);
        const savedToken = await getStoredItem(TOKEN_KEY);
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
    setTouchedEmail(true);
    setTouchedPassword(true);
    setAuthError(null);

    const eErr = validateEmail(email);
    const pErr = validatePassword(password);
    if (eErr || pErr) {
      setAuthError(eErr || pErr);
      return;
    }

    setAuthBusy(true);
    try {
      const res =
        authMode === "signin"
          ? await api.login(email.trim(), password)
          : await api.register(email.trim(), password, name.trim());
      await setStoredItem(TOKEN_KEY, res.access_token);
      setToken(res.access_token);
      setUser(res.user);
    } catch (err: any) {
      const msg = err.message || "Failed to authenticate";
      setAuthError(msg);
      Alert.alert("Authentication Error", msg);
    } finally {
      setAuthBusy(false);
    }
  };

  const handleSignOut = async () => {
    await deleteStoredItem(TOKEN_KEY);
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
      <SafeAreaView style={[styles.centerScreen, { backgroundColor: theme.bg }]}>
        <StatusBar style={themeMode === "dark" ? "light" : "dark"} />
        <ActivityIndicator size="large" color={theme.accent} />
      </SafeAreaView>
    );
  }

  if (!user) {
    return (
      <ImageBackground
        source={themeMode === "dark" ? BG_DARK : BG_LIGHT}
        style={[styles.container, { backgroundColor: theme.bg }]}
        imageStyle={{ opacity: themeMode === "dark" ? 0.28 : 0.35, resizeMode: "cover" }}
      >
        <SafeAreaView style={styles.container}>
          <StatusBar style={themeMode === "dark" ? "light" : "dark"} />
          <ScrollView contentContainerStyle={styles.authWrap}>
          <View style={styles.authTopBar}>
            <View style={[styles.liveBadge, { backgroundColor: theme.chipBg, borderColor: theme.border }]}>
              <Text style={[styles.liveBadgeText, { color: theme.accent }]}>✨ AI CREATOR STUDIO</Text>
            </View>
            <TouchableOpacity
              style={[styles.themeBtn, { backgroundColor: theme.card, borderColor: theme.border }]}
              onPress={toggleTheme}
            >
              <Text style={[styles.themeBtnText, { color: theme.text }]}>
                {themeMode === "dark" ? "☀️ Light" : "🌙 Dark"}
              </Text>
            </TouchableOpacity>
          </View>

          <View style={styles.heroBlock}>
            <Text style={[styles.brandTitle, { color: theme.text }]}>Auto Shorts</Text>
            <Text style={[styles.brandSub, { color: theme.subtext }]}>
              Drop a topic. Our AI scripts, voices, illustrates & posts 9:16 YouTube Shorts on autopilot.
            </Text>

            <View style={styles.stickerRow}>
              {STICKERS.map((s) => (
                <View
                  key={s.label}
                  style={[
                    styles.sticker,
                    {
                      backgroundColor: s.bg,
                      borderColor: theme.stickerBorder,
                      transform: [{ rotate: s.rotate }],
                    },
                  ]}
                >
                  <Text style={[styles.stickerText, { color: s.fg }]}>{s.label}</Text>
                </View>
              ))}
            </View>
          </View>

          <View
            style={[
              styles.authCard,
              {
                backgroundColor: theme.card,
                borderColor: theme.border,
              },
            ]}
          >
            <View style={[styles.tabRow, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <TouchableOpacity
                style={[styles.tabPill, authMode === "signin" && { backgroundColor: theme.accent }]}
                onPress={() => {
                  setAuthMode("signin");
                  setAuthError(null);
                }}
              >
                <Text
                  style={[
                    styles.tabPillText,
                    { color: authMode === "signin" ? "#FFFFFF" : theme.subtext },
                  ]}
                >
                  Sign In
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.tabPill, authMode === "signup" && { backgroundColor: theme.accent }]}
                onPress={() => {
                  setAuthMode("signup");
                  setAuthError(null);
                }}
              >
                <Text
                  style={[
                    styles.tabPillText,
                    { color: authMode === "signup" ? "#FFFFFF" : theme.subtext },
                  ]}
                >
                  Create Account
                </Text>
              </TouchableOpacity>
            </View>

            {authMode === "signup" && (
              <>
                <Text style={[styles.label, { color: theme.text }]}>Creator Name</Text>
                <TextInput
                  style={[
                    styles.input,
                    { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border },
                  ]}
                  placeholder="e.g. Vaibhav Singh"
                  placeholderTextColor={theme.subtext}
                  value={name}
                  onChangeText={setName}
                />
              </>
            )}

            <Text style={[styles.label, { color: theme.text }]}>Gmail / Email Address</Text>
            <TextInput
              style={[
                styles.input,
                {
                  backgroundColor: theme.surface,
                  color: theme.text,
                  borderColor: emailError ? theme.danger : theme.border,
                },
              ]}
              placeholder="you@gmail.com"
              placeholderTextColor={theme.subtext}
              autoCapitalize="none"
              keyboardType="email-address"
              value={email}
              onChangeText={(val) => {
                setEmail(val);
                if (!touchedEmail) setTouchedEmail(true);
              }}
              onBlur={() => setTouchedEmail(true)}
            />
            {emailError && <Text style={[styles.fieldError, { color: theme.danger }]}>{emailError}</Text>}

            <Text style={[styles.label, { color: theme.text }]}>Password</Text>
            <View
              style={[
                styles.passwordRow,
                {
                  backgroundColor: theme.surface,
                  borderColor: passwordError ? theme.danger : theme.border,
                },
              ]}
            >
              <TextInput
                style={[styles.passwordInput, { color: theme.text }]}
                placeholder="Min 8 chars, Upper + Lower + Special"
                placeholderTextColor={theme.subtext}
                secureTextEntry={!showPassword}
                value={password}
                onChangeText={(val) => {
                  setPassword(val);
                  if (!touchedPassword) setTouchedPassword(true);
                }}
                onBlur={() => setTouchedPassword(true)}
              />
              <TouchableOpacity onPress={() => setShowPassword((v) => !v)} style={styles.eyeBtn}>
                <Text style={{ color: theme.accent, fontWeight: "700", fontSize: 12 }}>
                  {showPassword ? "Hide" : "Show"}
                </Text>
              </TouchableOpacity>
            </View>
            {passwordError && <Text style={[styles.fieldError, { color: theme.danger }]}>{passwordError}</Text>}

            {authError && (
              <View style={[styles.errorBanner, { backgroundColor: theme.errorBg, borderColor: theme.danger }]}>
                <Text style={{ color: theme.danger, fontSize: 12, fontWeight: "600" }}>{authError}</Text>
              </View>
            )}

            <TouchableOpacity
              style={[styles.primaryBtn, { backgroundColor: theme.accent }]}
              onPress={handleAuth}
              disabled={authBusy}
            >
              <Text style={styles.primaryBtnText}>
                {authBusy ? "Launching..." : authMode === "signin" ? "Sign In →" : "Create Account →"}
              </Text>
            </TouchableOpacity>

            <Text style={[styles.label, { color: theme.subtext, marginTop: 12 }]}>Backend Server URL</Text>
            <TextInput
              style={[
                styles.input,
                { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border, marginBottom: 0 },
              ]}
              value={apiUrl}
              onChangeText={async (val) => {
                setApiUrl(val);
                await setStoredItem(API_URL_KEY, val);
              }}
              autoCapitalize="none"
            />
          </View>
          </ScrollView>
        </SafeAreaView>
      </ImageBackground>
    );
  }

  return (
    <ImageBackground
      source={themeMode === "dark" ? BG_DARK : BG_LIGHT}
      style={[styles.container, { backgroundColor: theme.bg }]}
      imageStyle={{ opacity: themeMode === "dark" ? 0.22 : 0.28, resizeMode: "cover" }}
    >
      <SafeAreaView style={styles.container}>
        <StatusBar style={themeMode === "dark" ? "light" : "dark"} />
        <View style={[styles.header, { borderBottomColor: theme.border }]}>
          <View>
            <Text style={[styles.headerTitle, { color: theme.text }]}>Auto Shorts</Text>
            <Text style={[styles.headerSub, { color: theme.subtext }]}>{headerIdentity}</Text>
          </View>
        <TouchableOpacity
          style={[styles.themeBtn, { backgroundColor: theme.card, borderColor: theme.border }]}
          onPress={toggleTheme}
        >
          <Text style={[styles.themeBtnText, { color: theme.text }]}>
            {themeMode === "dark" ? "☀️ Light" : "🌙 Dark"}
          </Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.body} contentContainerStyle={{ paddingBottom: 32 }}>
        {tab === "studio" && (
          <>
            <View style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
              <Text style={[styles.sectionTitle, { color: theme.text }]}>Generate New Short</Text>
              <Text style={[styles.label, { color: theme.subtext }]}>Channel</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 10 }}>
                {channels.map((c) => (
                  <TouchableOpacity
                    key={c.id}
                    style={[
                      styles.chip,
                      { backgroundColor: selectedChannelId === c.id ? theme.accent : theme.chipBg },
                    ]}
                    onPress={() => setSelectedChannelId(c.id)}
                  >
                    <Text style={[styles.chipText, { color: selectedChannelId === c.id ? "#FFF" : theme.text }]}>
                      {c.title}
                    </Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>

              <TextInput
                style={[styles.input, { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border }]}
                placeholder="Topic (blank = auto-discover from feeds)"
                placeholderTextColor={theme.subtext}
                value={topic}
                onChangeText={setTopic}
              />

              <Text style={[styles.label, { color: theme.subtext }]}>Publish Mode</Text>
              <View style={styles.rowWrap}>
                {(["dry_run", "unlisted", "scheduled", "public"] as const).map((m) => (
                  <Pressable
                    key={m}
                    style={[styles.chip, { backgroundColor: privacy === m ? theme.accent : theme.chipBg }]}
                    onPress={() => setPrivacy(m)}
                    {...({
                      onMouseEnter: () => setHoveredHint(m),
                      onMouseLeave: () => setHoveredHint((prev) => (prev === m ? null : prev)),
                    } as any)}
                  >
                    <Text style={[styles.chipText, { color: privacy === m ? "#FFF" : theme.text }]}>{m}</Text>
                  </Pressable>
                ))}
              </View>

              {privacy === "dry_run" && (
                <Pressable
                  style={styles.switchRow}
                  {...({
                    onMouseEnter: () => setHoveredHint("mock_ai"),
                    onMouseLeave: () => setHoveredHint((prev) => (prev === "mock_ai" ? null : prev)),
                  } as any)}
                >
                  <Text style={[styles.label, { color: theme.text }]}>Zero-API Mock Smoke Test ⓘ</Text>
                  <Switch value={mockAi} onValueChange={setMockAi} />
                </Pressable>
              )}

              {hoveredHint && (
                <View style={[styles.tooltipBox, { backgroundColor: theme.surface, borderColor: theme.accent }]}>
                  <Text style={{ color: theme.text, fontSize: 12 }}>
                    <Text style={{ fontWeight: "800", color: theme.accent }}>
                      {hoveredHint === "mock_ai" ? "Zero-API Mock Smoke Test" : hoveredHint}:{" "}
                    </Text>
                    {PUBLISH_HINTS[hoveredHint]}
                  </Text>
                </View>
              )}

              <TouchableOpacity
                style={[styles.primaryBtn, { backgroundColor: theme.accent }]}
                onPress={handleCreateJob}
                disabled={creatingJob}
              >
                <Text style={styles.primaryBtnText}>{creatingJob ? "Starting..." : "Run Pipeline"}</Text>
              </TouchableOpacity>
            </View>

            <Text style={[styles.sectionTitle, { color: theme.text, marginTop: 16 }]}>Recent Jobs</Text>
            {jobs.map((j) => (
              <View key={j.id} style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
                <Text style={[styles.jobTitle, { color: theme.text }]}>
                  {j.youtube_title || j.topic || "Auto-Discover Short"}
                </Text>
                <Text style={[styles.muted, { color: theme.subtext }]}>
                  Status: {j.status} ({j.current_stage} · {j.progress_pct}%) · Mode: {j.privacy_mode}
                </Text>
                {j.error_message ? <Text style={[styles.errorText, { color: theme.danger }]}>{j.error_message}</Text> : null}
                {j.status === "completed" && (
                  <TouchableOpacity
                    style={[styles.secondaryBtn, { backgroundColor: theme.chipBg }]}
                    onPress={() => setPreviewJob(j)}
                  >
                    <Text style={[styles.secondaryBtnText, { color: theme.text }]}>Preview 9:16 Video</Text>
                  </TouchableOpacity>
                )}
              </View>
            ))}
          </>
        )}

        {tab === "channels" && (
          <>
            <View style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
              <Text style={[styles.sectionTitle, { color: theme.text }]}>Add Channel</Text>
              <TextInput
                style={[styles.input, { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border }]}
                placeholder="Channel Name (e.g. Sdet-Tanden)"
                placeholderTextColor={theme.subtext}
                value={newTitle}
                onChangeText={setNewTitle}
              />
              <TextInput
                style={[styles.input, { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border }]}
                placeholder="Handle (e.g. @sdetTanden)"
                placeholderTextColor={theme.subtext}
                value={newHandle}
                onChangeText={setNewHandle}
              />
              <TextInput
                style={[styles.input, { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border }]}
                placeholder="Niche"
                placeholderTextColor={theme.subtext}
                value={newNiche}
                onChangeText={setNewNiche}
              />
              <View style={styles.rowWrap}>
                {(["hinglish", "english"] as const).map((l) => (
                  <TouchableOpacity
                    key={l}
                    style={[styles.chip, { backgroundColor: newLang === l ? theme.accent : theme.chipBg }]}
                    onPress={() => setNewLang(l)}
                  >
                    <Text style={[styles.chipText, { color: newLang === l ? "#FFF" : theme.text }]}>{l}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <TextInput
                style={[styles.input, { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border }]}
                placeholder="Daily Publish IST (e.g. 17:00)"
                placeholderTextColor={theme.subtext}
                value={newTime}
                onChangeText={setNewTime}
              />
              <TouchableOpacity style={[styles.primaryBtn, { backgroundColor: theme.accent }]} onPress={handleCreateChannel}>
                <Text style={styles.primaryBtnText}>Create Channel</Text>
              </TouchableOpacity>
            </View>

            {channels.map((c) => (
              <View key={c.id} style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
                <Text style={[styles.jobTitle, { color: theme.text }]}>
                  {c.title} {c.handle ? `(${c.handle})` : ""}
                </Text>
                <Text style={[styles.muted, { color: theme.subtext }]}>
                  {c.niche} · {c.language_mode} · {c.schedule_time_ist} IST
                </Text>
                <View style={styles.switchRow}>
                  <Text style={[styles.label, { color: theme.text }]}>Auto-Publish Daily</Text>
                  <Switch
                    value={c.auto_publish_enabled}
                    onValueChange={async (val) => {
                      await api.toggleAutoPublish(c.id, val);
                      await refreshData();
                    }}
                  />
                </View>
                <TouchableOpacity
                  style={[styles.secondaryBtn, { backgroundColor: theme.chipBg }]}
                  onPress={() => handleConnectYouTube(c.id)}
                >
                  <Text style={[styles.secondaryBtnText, { color: theme.text }]}>
                    {c.youtube_connected ? "YouTube Connected (Reconnect)" : "Connect YouTube Channel"}
                  </Text>
                </TouchableOpacity>
              </View>
            ))}
          </>
        )}

        {tab === "settings" && (
          <View style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
            <Text style={[styles.sectionTitle, { color: theme.text }]}>Settings & Play Store Compliance</Text>
            <Text style={[styles.label, { color: theme.subtext }]}>Backend Server URL</Text>
            <TextInput
              style={[styles.input, { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border }]}
              value={apiUrl}
              onChangeText={async (val) => {
                setApiUrl(val);
                await setStoredItem(API_URL_KEY, val);
              }}
              autoCapitalize="none"
            />
            <TouchableOpacity
              style={[styles.secondaryBtn, { backgroundColor: theme.chipBg }]}
              onPress={() => WebBrowser.openBrowserAsync(`${apiUrl.replace(/\/+$/, "")}/privacy`)}
            >
              <Text style={[styles.secondaryBtnText, { color: theme.text }]}>View Privacy Policy</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.secondaryBtn, { backgroundColor: theme.chipBg }]} onPress={handleSignOut}>
              <Text style={[styles.secondaryBtnText, { color: theme.text }]}>Sign Out</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.dangerBtn, { backgroundColor: theme.danger }]} onPress={handleDeleteAccount}>
              <Text style={styles.primaryBtnText}>Delete Account & All Data</Text>
            </TouchableOpacity>
          </View>
        )}
      </ScrollView>

      <View style={[styles.navbar, { borderTopColor: theme.border, backgroundColor: theme.surface }]}>
        {(["studio", "channels", "settings"] as const).map((k) => (
          <TouchableOpacity key={k} style={styles.navItem} onPress={() => setTab(k)}>
            <Text style={[styles.navText, { color: tab === k ? theme.accent : theme.subtext }]}>
              {k.toUpperCase()}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <Modal visible={previewJob !== null} animationType="slide" onRequestClose={() => setPreviewJob(null)}>
        <SafeAreaView style={[styles.container, { backgroundColor: theme.bg }]}>
          <View style={[styles.header, { borderBottomColor: theme.border }]}>
            <Text style={[styles.headerTitle, { color: theme.text }]}>
              {previewJob?.youtube_title || "Short Preview"}
            </Text>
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
          <TouchableOpacity
            style={[styles.primaryBtn, { margin: 16, backgroundColor: theme.accent }]}
            onPress={() => setPreviewJob(null)}
          >
            <Text style={styles.primaryBtnText}>Close Preview</Text>
          </TouchableOpacity>
        </SafeAreaView>
      </Modal>
      </SafeAreaView>
    </ImageBackground>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  centerScreen: { flex: 1, alignItems: "center", justifyContent: "center" },
  authWrap: { flexGrow: 1, justifyContent: "center", padding: 20, maxWidth: 500, width: "100%", alignSelf: "center" },
  authTopBar: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 16 },
  liveBadge: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1 },
  liveBadgeText: { fontSize: 11, fontWeight: "800", letterSpacing: 0.5 },
  themeBtn: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: 999, borderWidth: 1.5 },
  themeBtnText: { fontSize: 12, fontWeight: "700" },
  heroBlock: { alignItems: "center", marginBottom: 20 },
  brandTitle: { fontSize: 36, fontWeight: "900", letterSpacing: -1, textAlign: "center" },
  brandSub: { fontSize: 14, textAlign: "center", marginTop: 6, lineHeight: 20, paddingHorizontal: 8 },
  stickerRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 8, marginTop: 14 },
  sticker: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 10,
    borderWidth: 2,
    shadowColor: "#000",
    shadowOffset: { width: 2, height: 3 },
    shadowOpacity: 0.35,
    shadowRadius: 0,
    elevation: 4,
  },
  stickerText: { fontSize: 11, fontWeight: "900", letterSpacing: 0.3 },
  authCard: { borderRadius: 20, padding: 20, borderWidth: 2 },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
  },
  headerTitle: { fontSize: 20, fontWeight: "900" },
  headerSub: { fontSize: 12, marginTop: 2 },
  body: { flex: 1, padding: 16, maxWidth: 680, width: "100%", alignSelf: "center" },
  card: { borderRadius: 16, padding: 16, marginBottom: 14, borderWidth: 1.5 },
  tabRow: { flexDirection: "row", borderRadius: 12, padding: 4, marginBottom: 14, borderWidth: 1 },
  tabPill: { flex: 1, paddingVertical: 9, alignItems: "center", borderRadius: 9 },
  tabPillText: { fontWeight: "800", fontSize: 13 },
  sectionTitle: { fontSize: 16, fontWeight: "800", marginBottom: 10 },
  label: { fontSize: 12, fontWeight: "700", marginBottom: 6, marginTop: 6 },
  input: {
    borderRadius: 12,
    borderWidth: 1.5,
    paddingHorizontal: 13,
    paddingVertical: 11,
    marginBottom: 8,
    fontSize: 14,
  },
  passwordRow: {
    flexDirection: "row",
    alignItems: "center",
    borderRadius: 12,
    borderWidth: 1.5,
    marginBottom: 8,
  },
  passwordInput: { flex: 1, paddingHorizontal: 13, paddingVertical: 11, fontSize: 14 },
  eyeBtn: { paddingHorizontal: 12, paddingVertical: 10 },
  fieldError: { fontSize: 12, fontWeight: "600", marginBottom: 6 },
  tooltipBox: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 10, borderWidth: 1, marginBottom: 10 },
  errorBanner: { padding: 10, borderRadius: 10, borderWidth: 1, marginBottom: 10 },
  rowWrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 10 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 20, marginRight: 8 },
  chipText: { fontSize: 12, fontWeight: "700" },
  switchRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginVertical: 8 },
  primaryBtn: { borderRadius: 12, paddingVertical: 13, alignItems: "center", marginTop: 6 },
  primaryBtnText: { color: "#FFFFFF", fontWeight: "800", fontSize: 14 },
  secondaryBtn: { borderRadius: 12, paddingVertical: 10, alignItems: "center", marginTop: 10 },
  secondaryBtnText: { fontWeight: "700", fontSize: 13 },
  dangerBtn: { borderRadius: 12, paddingVertical: 12, alignItems: "center", marginTop: 16 },
  jobTitle: { fontWeight: "800", fontSize: 14, marginBottom: 4 },
  muted: { fontSize: 12 },
  errorText: { fontSize: 12, marginTop: 6 },
  navbar: { flexDirection: "row", borderTopWidth: 1 },
  navItem: { flex: 1, paddingVertical: 12, alignItems: "center" },
  navText: { fontSize: 12, fontWeight: "800" },
});
