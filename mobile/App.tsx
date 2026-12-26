import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  ImageBackground,
  Modal,
  Platform,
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
import { Ionicons } from "@expo/vector-icons";
import { ResizeMode, Video } from "expo-av";
import * as WebBrowser from "expo-web-browser";
import { ApiClient, ApiKeyField, ApiKeyStatus, Channel, Job, User } from "./src/api";
import { deleteStoredItem, getStoredItem, setStoredItem } from "./src/storage";
import { TimePickerModal, format24To12 } from "./src/TimePickerModal";
import { validateEmail, validatePassword } from "./src/validation";

const BG_DARK = require("./assets/bg-dark.jpg");
const BG_LIGHT = require("./assets/bg-light.jpg");

const NO_OUTLINE: any =
  Platform.OS === "web" ? { outlineStyle: "none", outlineWidth: 0, boxShadow: "none" } : {};

const DEFAULT_API_URL = process.env.EXPO_PUBLIC_API_URL || "http://10.0.2.2:8000";
const TOKEN_KEY = "sp_auth_token";
const API_URL_KEY = "sp_api_url";
const THEME_KEY = "sp_theme_mode";

type TabKey = "studio" | "channels" | "api_keys" | "settings";
type ThemeMode = "dark" | "light";

const THEMES = {
  dark: {
    bg: "#09090F",
    card: "rgba(17, 19, 34, 0.90)",
    surface: "rgba(11, 12, 22, 0.94)",
    border: "#323654",
    stickerBorder: "#C084FC",
    text: "#F9FAFB",
    subtext: "#B4B9CE",
    accent: "#8B5CF6",
    accentSecondary: "#EC4899",
    chipBg: "#1E223B",
    danger: "#EF4444",
    success: "#22C55E",
    warn: "#F59E0B",
    errorBg: "rgba(239, 68, 68, 0.16)",
    infoBg: "rgba(139, 92, 246, 0.16)",
  },
  light: {
    bg: "#FFFDF7",
    card: "rgba(255, 255, 255, 0.92)",
    surface: "rgba(248, 250, 252, 0.96)",
    border: "#18181B",
    stickerBorder: "#18181B",
    text: "#111827",
    subtext: "#4B5563",
    accent: "#7C3AED",
    accentSecondary: "#DB2777",
    chipBg: "#EDE9FE",
    danger: "#DC2626",
    success: "#16A34A",
    warn: "#D97706",
    errorBg: "rgba(220, 38, 38, 0.10)",
    infoBg: "rgba(124, 58, 237, 0.10)",
  },
};

type StickerDef = { label: string; bgDark: string; bgLight: string; fgDark: string; fgLight: string; rotate: string };

const PAGE_STICKERS: Record<"auth" | TabKey, StickerDef[]> = {
  auth: [
    { label: "🎬 9:16 AUTO-PILOT", bgDark: "rgba(139,92,246,0.92)", bgLight: "#8B5CF6", fgDark: "#FFF", fgLight: "#FFF", rotate: "-2deg" },
    { label: "⚡ AI VOICE + CAPTIONS", bgDark: "rgba(236,72,153,0.92)", bgLight: "#EC4899", fgDark: "#FFF", fgLight: "#FFF", rotate: "2deg" },
    { label: "🔥 ZERO EDITING", bgDark: "rgba(250,204,21,0.92)", bgLight: "#FACC15", fgDark: "#111827", fgLight: "#111827", rotate: "-1.5deg" },
    { label: "🚀 5 PM DAILY DROP", bgDark: "rgba(6,182,212,0.92)", bgLight: "#22D3EE", fgDark: "#09090F", fgLight: "#09090F", rotate: "1.5deg" },
  ],
  studio: [
    { label: "🎬 9:16 REEL ENGINE", bgDark: "rgba(139,92,246,0.90)", bgLight: "#A78BFA", fgDark: "#FFF", fgLight: "#111827", rotate: "-1.8deg" },
    { label: "🔥 VIRAL HOOKS", bgDark: "rgba(236,72,153,0.90)", bgLight: "#F472B6", fgDark: "#FFF", fgLight: "#111827", rotate: "1.6deg" },
    { label: "🎙️ AI VOICEOVER", bgDark: "rgba(250,204,21,0.92)", bgLight: "#FDE047", fgDark: "#111827", fgLight: "#111827", rotate: "-1.2deg" },
    { label: "📈 YT SHORTS READY", bgDark: "rgba(34,197,94,0.90)", bgLight: "#4ADE80", fgDark: "#052E16", fgLight: "#052E16", rotate: "1.4deg" },
  ],
  channels: [
    { label: "📺 YT OAUTH SYNC", bgDark: "rgba(239,68,68,0.90)", bgLight: "#FB7185", fgDark: "#FFF", fgLight: "#111827", rotate: "-1.6deg" },
    { label: "🗓️ 12:30 / 17:00 IST", bgDark: "rgba(6,182,212,0.90)", bgLight: "#67E8F9", fgDark: "#09090F", fgLight: "#09090F", rotate: "1.5deg" },
    { label: "🗣️ HINGLISH / EN", bgDark: "rgba(139,92,246,0.90)", bgLight: "#C4B5FD", fgDark: "#FFF", fgLight: "#111827", rotate: "-1.4deg" },
    { label: "🎯 NICHE LOCKED", bgDark: "rgba(250,204,21,0.92)", bgLight: "#FDE047", fgDark: "#111827", fgLight: "#111827", rotate: "1.8deg" },
  ],
  api_keys: [
    { label: "🔑 YOUR OWN KEYS", bgDark: "rgba(250,204,21,0.92)", bgLight: "#FDE047", fgDark: "#111827", fgLight: "#111827", rotate: "-1.5deg" },
    { label: "⚡ GROQ + SARVAM", bgDark: "rgba(139,92,246,0.90)", bgLight: "#A78BFA", fgDark: "#FFF", fgLight: "#111827", rotate: "1.7deg" },
    { label: "☁️ CLOUDFLARE FLUX", bgDark: "rgba(6,182,212,0.90)", bgLight: "#67E8F9", fgDark: "#09090F", fgLight: "#09090F", rotate: "-1.3deg" },
    { label: "📊 LIVE QUOTA METER", bgDark: "rgba(34,197,94,0.90)", bgLight: "#4ADE80", fgDark: "#052E16", fgLight: "#052E16", rotate: "1.4deg" },
  ],
  settings: [
    { label: "🌗 THEME SYNC", bgDark: "rgba(139,92,246,0.90)", bgLight: "#C4B5FD", fgDark: "#FFF", fgLight: "#111827", rotate: "-1.6deg" },
    { label: "🔒 PRIVACY FIRST", bgDark: "rgba(6,182,212,0.90)", bgLight: "#67E8F9", fgDark: "#09090F", fgLight: "#09090F", rotate: "1.4deg" },
    { label: "🧹 ONE-TAP DELETE", bgDark: "rgba(239,68,68,0.90)", bgLight: "#FCA5A5", fgDark: "#FFF", fgLight: "#111827", rotate: "-1.2deg" },
    { label: "📱 PLAY STORE READY", bgDark: "rgba(250,204,21,0.92)", bgLight: "#FDE047", fgDark: "#111827", fgLight: "#111827", rotate: "1.6deg" },
  ],
};

const PUBLISH_HINTS: Record<"dry_run" | "unlisted" | "scheduled" | "public" | "mock_ai", string> = {
  dry_run: "Renders video & runs QA locally without uploading to YouTube.",
  unlisted: "Uploads to YouTube as Unlisted (only people with the link can view).",
  scheduled: "Uploads to YouTube and auto-publishes at your channel's scheduled IST time.",
  public: "Uploads and publishes immediately to everyone on YouTube.",
  mock_ai:
    "Toggle ON to run a free sample-asset test (0 Sarvam/Groq/Cloudflare/YouTube API calls). Toggle OFF to generate a real AI Short.",
};

const API_KEY_META: { field: ApiKeyField; label: string; hint: string; placeholder: string; hasQuota?: boolean }[] = [
  { field: "SARVAM_API_KEY", label: "Sarvam AI Key (Hinglish TTS)", hint: "Natural Indian Hinglish voiceovers (bulbul:v4-flash)", placeholder: "sk_...", hasQuota: true },
  { field: "GROQ_API_KEY", label: "Groq API Key (Fast LLM)", hint: "Primary free-tier script & review generator", placeholder: "gsk_...", hasQuota: true },
  { field: "GEMINI_API_KEY", label: "Gemini API Key (Optional)", hint: "Gemini script, image & vision QA", placeholder: "AIza... or AQ...", hasQuota: true },
  { field: "CLOUDFLARE_API_TOKEN", label: "Cloudflare Workers AI Token", hint: "Flux 2D illustrations & LLM fallback (10k neurons/day free)", placeholder: "cfut_...", hasQuota: true },
  { field: "CLOUDFLARE_ACCOUNT_ID", label: "Cloudflare Account ID", hint: "32-char Account ID paired with your Cloudflare token", placeholder: "d30c556de7...", hasQuota: false },
  { field: "TAVILY_API_KEY", label: "Tavily Search Key (Optional)", hint: "Fetches live web evidence for custom topic keywords", placeholder: "tvly-...", hasQuota: true },
];

const NICHE_PRESETS = ["SDET, QA & AI Testing", "AI Tools & Tech", "Coding & DevTools", "Fintech & Career"];
const TIME_PRESETS = ["12:30", "17:00"] as const;

export default function App() {
  const [themeMode, setThemeMode] = useState<ThemeMode>("dark");
  const theme = THEMES[themeMode];

  const [apiUrl, setApiUrl] = useState(DEFAULT_API_URL);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);

  const [focusedField, setFocusedField] = useState<string | null>(null);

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
  const [timePickerVisible, setTimePickerVisible] = useState(false);

  const [topic, setTopic] = useState("");
  const [privacy, setPrivacy] = useState<"dry_run" | "unlisted" | "scheduled" | "public">("dry_run");
  const [mockAi, setMockAi] = useState(false);
  const [creatingJob, setCreatingJob] = useState(false);
  const [previewJob, setPreviewJob] = useState<Job | null>(null);
  const [hoveredHint, setHoveredHint] = useState<keyof typeof PUBLISH_HINTS | null>(null);

  const [apiKeyStatuses, setApiKeyStatuses] = useState<Partial<Record<ApiKeyField, ApiKeyStatus>>>({});
  const [apiKeyInputs, setApiKeyInputs] = useState<Partial<Record<ApiKeyField, string>>>({});
  const [visibleKeys, setVisibleKeys] = useState<Partial<Record<ApiKeyField, boolean>>>({});
  const [savingKeys, setSavingKeys] = useState(false);
  const [checkingLimits, setCheckingLimits] = useState(false);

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

  const borderFor = (field: string, hasError = false) => {
    if (hasError) return theme.danger;
    if (focusedField === field) return theme.accent;
    return theme.border;
  };

  const toggleTheme = async () => {
    const next: ThemeMode = themeMode === "dark" ? "light" : "dark";
    setThemeMode(next);
    await setStoredItem(THEME_KEY, next);
  };

  const refreshData = useCallback(async () => {
    if (!token) return;
    const [chRes, jobRes, keysRes] = await Promise.all([
      api.listChannels(),
      api.listJobs(),
      api.getApiKeys().catch(() => ({ keys: {} })),
    ]);
    setChannels(chRes.channels);
    setJobs(jobRes.jobs);
    if (keysRes.keys) setApiKeyStatuses(keysRes.keys);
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
    setApiKeyStatuses({});
    setApiKeyInputs({});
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
    if (!newTitle.trim()) {
      Alert.alert("Missing Name", "Please enter a Channel Name.");
      return;
    }
    try {
      const res = await api.createChannel({
        title: newTitle.trim(),
        handle: newHandle.trim(),
        niche: newNiche.trim(),
        language_mode: newLang,
        schedule_time_ist: newTime,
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

  const handleSaveApiKeys = async () => {
    const payload: Partial<Record<ApiKeyField, string>> = {};
    for (const meta of API_KEY_META) {
      const val = apiKeyInputs[meta.field];
      if (val !== undefined && val.trim() !== "") {
        payload[meta.field] = val.trim();
      }
    }
    if (Object.keys(payload).length === 0) {
      Alert.alert("Nothing to Update", "Enter at least one API key to save.");
      return;
    }
    setSavingKeys(true);
    try {
      const res = await api.updateApiKeys(payload);
      setApiKeyStatuses(res.keys);
      setApiKeyInputs({});
      const checked = await api.checkApiKeys().catch(() => null);
      if (checked?.keys) setApiKeyStatuses(checked.keys);
      Alert.alert("Saved", "Your API keys are saved and live limits refreshed.");
    } catch (err: any) {
      Alert.alert("Save Failed", err.message);
    } finally {
      setSavingKeys(false);
    }
  };

  const handleCheckLimits = async () => {
    setCheckingLimits(true);
    try {
      const res = await api.checkApiKeys();
      setApiKeyStatuses(res.keys);
    } catch (err: any) {
      Alert.alert("Quota Check Failed", err.message);
    } finally {
      setCheckingLimits(false);
    }
  };

  const handleClearKey = async (field: ApiKeyField) => {
    try {
      const res = await api.updateApiKeys({ [field]: "" });
      setApiKeyStatuses(res.keys);
    } catch (err: any) {
      Alert.alert("Error", err.message);
    }
  };

  const renderStickerStrip = (page: "auth" | TabKey) => (
    <View style={styles.stickerRow}>
      {PAGE_STICKERS[page].map((s) => (
        <View
          key={s.label}
          style={[
            styles.sticker,
            {
              backgroundColor: themeMode === "dark" ? s.bgDark : s.bgLight,
              borderColor: theme.stickerBorder,
              transform: [{ rotate: s.rotate }],
            },
          ]}
        >
          <Text style={[styles.stickerText, { color: themeMode === "dark" ? s.fgDark : s.fgLight }]}>
            {s.label}
          </Text>
        </View>
      ))}
    </View>
  );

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
        imageStyle={{ opacity: themeMode === "dark" ? 0.65 : 0.68, resizeMode: "cover" }}
      >
        <SafeAreaView style={styles.container}>
          <StatusBar style={themeMode === "dark" ? "light" : "dark"} />
          <ScrollView contentContainerStyle={styles.authWrap}>
            <View style={styles.authTopBar}>
              <View style={[styles.liveBadge, { backgroundColor: theme.card, borderColor: theme.border }]}>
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
              {renderStickerStrip("auth")}
            </View>

            <View style={[styles.authCard, { backgroundColor: theme.card, borderColor: theme.border }]}>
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
                  <View
                    style={[
                      styles.fieldBox,
                      { backgroundColor: theme.surface, borderColor: borderFor("name") },
                    ]}
                  >
                    <TextInput
                      style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                      placeholder="e.g. Vaibhav Singh"
                      placeholderTextColor={theme.subtext}
                      value={name}
                      onChangeText={setName}
                      onFocus={() => setFocusedField("name")}
                      onBlur={() => setFocusedField((f) => (f === "name" ? null : f))}
                    />
                  </View>
                </>
              )}

              <Text style={[styles.label, { color: theme.text }]}>Gmail / Email Address</Text>
              <View
                style={[
                  styles.fieldBox,
                  { backgroundColor: theme.surface, borderColor: borderFor("email", Boolean(emailError)) },
                ]}
              >
                <TextInput
                  style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                  placeholder="you@gmail.com"
                  placeholderTextColor={theme.subtext}
                  autoCapitalize="none"
                  keyboardType="email-address"
                  value={email}
                  onChangeText={(val) => {
                    setEmail(val);
                    if (!touchedEmail) setTouchedEmail(true);
                  }}
                  onFocus={() => setFocusedField("email")}
                  onBlur={() => {
                    setTouchedEmail(true);
                    setFocusedField((f) => (f === "email" ? null : f));
                  }}
                />
              </View>
              {emailError && <Text style={[styles.fieldError, { color: theme.danger }]}>{emailError}</Text>}

              <Text style={[styles.label, { color: theme.text }]}>Password</Text>
              <View
                style={[
                  styles.fieldBox,
                  { backgroundColor: theme.surface, borderColor: borderFor("password", Boolean(passwordError)) },
                ]}
              >
                <TextInput
                  style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                  placeholder="Upper + Lower + Special char, no edge spaces"
                  placeholderTextColor={theme.subtext}
                  secureTextEntry={!showPassword}
                  value={password}
                  onChangeText={(val) => {
                    setPassword(val);
                    if (!touchedPassword) setTouchedPassword(true);
                  }}
                  onFocus={() => setFocusedField("password")}
                  onBlur={() => {
                    setTouchedPassword(true);
                    setFocusedField((f) => (f === "password" ? null : f));
                  }}
                />
                <TouchableOpacity
                  onPress={() => setShowPassword((v) => !v)}
                  style={[styles.eyeChip, { backgroundColor: theme.chipBg }]}
                >
                  <Ionicons
                    name={showPassword ? "eye-off-outline" : "eye-outline"}
                    size={15}
                    color={theme.accent}
                  />
                  <Text style={{ color: theme.accent, fontWeight: "800", fontSize: 11, marginLeft: 4 }}>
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
              <View
                style={[
                  styles.fieldBox,
                  { backgroundColor: theme.surface, borderColor: borderFor("apiUrl"), marginBottom: 0 },
                ]}
              >
                <TextInput
                  style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                  value={apiUrl}
                  onChangeText={async (val) => {
                    setApiUrl(val);
                    await setStoredItem(API_URL_KEY, val);
                  }}
                  onFocus={() => setFocusedField("apiUrl")}
                  onBlur={() => setFocusedField((f) => (f === "apiUrl" ? null : f))}
                  autoCapitalize="none"
                />
              </View>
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
      imageStyle={{ opacity: themeMode === "dark" ? 0.65 : 0.68, resizeMode: "cover" }}
    >
      <SafeAreaView style={styles.container}>
        <StatusBar style={themeMode === "dark" ? "light" : "dark"} />
        <View style={[styles.header, { borderBottomColor: theme.border, backgroundColor: theme.surface }]}>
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
          <View style={{ marginBottom: 14 }}>{renderStickerStrip(tab)}</View>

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

                <Text style={[styles.label, { color: theme.subtext }]}>Topic</Text>
                <View
                  style={[
                    styles.fieldBox,
                    { backgroundColor: theme.surface, borderColor: borderFor("topic") },
                  ]}
                >
                  <TextInput
                    style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                    placeholder="Enter topic or leave blank to auto-discover"
                    placeholderTextColor={theme.subtext}
                    value={topic}
                    onChangeText={setTopic}
                    onFocus={() => setFocusedField("topic")}
                    onBlur={() => setFocusedField((f) => (f === "topic" ? null : f))}
                  />
                </View>

                <Text style={[styles.label, { color: theme.subtext }]}>Publish Mode (hover for details)</Text>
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
                  <View style={styles.switchRow}>
                    <View style={styles.infoLabelRow}>
                      <Text style={[styles.label, { color: theme.text, marginBottom: 0, marginTop: 0 }]}>
                        Zero-API Mock Smoke Test
                      </Text>
                      <Pressable
                        onPress={() => setHoveredHint((prev) => (prev === "mock_ai" ? null : "mock_ai"))}
                        style={[styles.infoBadge, { backgroundColor: theme.infoBg, borderColor: theme.accent }]}
                        {...({
                          onMouseEnter: () => setHoveredHint("mock_ai"),
                          onMouseLeave: () => setHoveredHint((prev) => (prev === "mock_ai" ? null : prev)),
                        } as any)}
                      >
                        <Ionicons name="information-circle" size={16} color={theme.accent} />
                      </Pressable>
                    </View>
                    <Switch value={mockAi} onValueChange={setMockAi} />
                  </View>
                )}

                {hoveredHint && (
                  <View style={[styles.tooltipBox, { backgroundColor: theme.surface, borderColor: theme.accent }]}>
                    <Text style={{ color: theme.text, fontSize: 12, lineHeight: 17 }}>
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

              <Text style={[styles.sectionTitle, { color: theme.text, marginTop: 12 }]}>Recent Jobs</Text>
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
              <View style={[styles.infoBanner, { backgroundColor: theme.card, borderColor: theme.accent }]}>
                <Ionicons name="logo-youtube" size={22} color="#EF4444" style={{ marginRight: 10 }} />
                <View style={{ flex: 1 }}>
                  <Text style={{ color: theme.text, fontWeight: "800", fontSize: 13 }}>
                    How Channels Work
                  </Text>
                  <Text style={{ color: theme.subtext, fontSize: 12, marginTop: 2, lineHeight: 17 }}>
                    Register your YouTube channel profile, niche, language, and daily drop slot, then link YouTube OAuth to unlock automated publishing.
                  </Text>
                </View>
              </View>

              <View style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
                <Text style={[styles.sectionTitle, { color: theme.text }]}>Create YouTube Channel</Text>

                <Text style={[styles.label, { color: theme.text }]}>Channel Name</Text>
                <View
                  style={[
                    styles.fieldBox,
                    { backgroundColor: theme.surface, borderColor: borderFor("chTitle") },
                  ]}
                >
                  <Ionicons name="tv-outline" size={18} color={theme.accent} style={styles.inputIcon} />
                  <TextInput
                    style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                    placeholder="e.g. Sdet-Tanden"
                    placeholderTextColor={theme.subtext}
                    value={newTitle}
                    onChangeText={setNewTitle}
                    onFocus={() => setFocusedField("chTitle")}
                    onBlur={() => setFocusedField((f) => (f === "chTitle" ? null : f))}
                  />
                </View>

                <Text style={[styles.label, { color: theme.text }]}>YouTube Handle</Text>
                <View
                  style={[
                    styles.fieldBox,
                    { backgroundColor: theme.surface, borderColor: borderFor("chHandle") },
                  ]}
                >
                  <Ionicons name="at-outline" size={18} color={theme.accent} style={styles.inputIcon} />
                  <TextInput
                    style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                    placeholder="e.g. @sdetTanden"
                    placeholderTextColor={theme.subtext}
                    value={newHandle}
                    onChangeText={setNewHandle}
                    onFocus={() => setFocusedField("chHandle")}
                    onBlur={() => setFocusedField((f) => (f === "chHandle" ? null : f))}
                  />
                </View>

                <Text style={[styles.label, { color: theme.text }]}>Content Niche</Text>
                <View
                  style={[
                    styles.fieldBox,
                    { backgroundColor: theme.surface, borderColor: borderFor("chNiche") },
                  ]}
                >
                  <Ionicons name="sparkles-outline" size={18} color={theme.accent} style={styles.inputIcon} />
                  <TextInput
                    style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                    placeholder="e.g. SDET, QA & AI Testing"
                    placeholderTextColor={theme.subtext}
                    value={newNiche}
                    onChangeText={setNewNiche}
                    onFocus={() => setFocusedField("chNiche")}
                    onBlur={() => setFocusedField((f) => (f === "chNiche" ? null : f))}
                  />
                </View>
                <View style={styles.rowWrap}>
                  {NICHE_PRESETS.map((preset) => (
                    <TouchableOpacity
                      key={preset}
                      style={[
                        styles.miniChip,
                        { backgroundColor: newNiche === preset ? theme.accent : theme.chipBg },
                      ]}
                      onPress={() => setNewNiche(preset)}
                    >
                      <Text style={{ color: newNiche === preset ? "#FFF" : theme.subtext, fontSize: 11, fontWeight: "700" }}>
                        {preset}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>

                <Text style={[styles.label, { color: theme.text }]}>Voice & Script Language</Text>
                <View style={styles.rowWrap}>
                  {(
                    [
                      { key: "hinglish", label: "Hinglish" },
                      { key: "english", label: "English" },
                    ] as const
                  ).map((lang) => (
                    <TouchableOpacity
                      key={lang.key}
                      style={[styles.chip, { backgroundColor: newLang === lang.key ? theme.accent : theme.chipBg }]}
                      onPress={() => setNewLang(lang.key)}
                    >
                      <Text style={[styles.chipText, { color: newLang === lang.key ? "#FFF" : theme.text }]}>
                        {lang.label}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>

                <Text style={[styles.label, { color: theme.text }]}>Daily Publish Time (IST)</Text>
                <TouchableOpacity
                  style={[
                    styles.fieldBox,
                    { backgroundColor: theme.surface, borderColor: theme.border, justifyContent: "space-between", paddingVertical: 11 },
                  ]}
                  onPress={() => setTimePickerVisible(true)}
                >
                  <View style={{ flexDirection: "row", alignItems: "center" }}>
                    <Ionicons name="time-outline" size={18} color={theme.accent} style={styles.inputIcon} />
                    <Text style={{ color: theme.text, fontSize: 14, fontWeight: "700" }}>
                      {format24To12(newTime)} IST ({newTime})
                    </Text>
                  </View>
                  <View style={[styles.eyeChip, { backgroundColor: theme.chipBg }]}>
                    <Ionicons name="create-outline" size={14} color={theme.accent} />
                    <Text style={{ color: theme.accent, fontWeight: "800", fontSize: 11, marginLeft: 4 }}>
                      Enter Time
                    </Text>
                  </View>
                </TouchableOpacity>
                <View style={styles.rowWrap}>
                  {TIME_PRESETS.map((t) => (
                    <TouchableOpacity
                      key={t}
                      style={[styles.miniChip, { backgroundColor: newTime === t ? theme.accent : theme.chipBg }]}
                      onPress={() => setNewTime(t)}
                    >
                      <Text style={{ color: newTime === t ? "#FFF" : theme.subtext, fontSize: 11, fontWeight: "700" }}>
                        {format24To12(t)} ({t})
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>

                <TouchableOpacity style={[styles.primaryBtn, { backgroundColor: theme.accent }]} onPress={handleCreateChannel}>
                  <Text style={styles.primaryBtnText}>Create Channel</Text>
                </TouchableOpacity>
              </View>

              {channels.map((c) => (
                <View key={c.id} style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
                  <View style={styles.channelCardTop}>
                    <View style={{ flex: 1 }}>
                      <Text style={[styles.jobTitle, { color: theme.text }]}>
                        {c.title} {c.handle ? `(${c.handle})` : ""}
                      </Text>
                      <Text style={[styles.muted, { color: theme.subtext }]}>
                        {c.niche} · {c.language_mode === "hinglish" ? "Hinglish" : "English"} · {c.schedule_time_ist} IST
                      </Text>
                    </View>
                    <View
                      style={[
                        styles.statusPill,
                        { backgroundColor: c.youtube_connected ? "rgba(34,197,94,0.16)" : theme.chipBg },
                      ]}
                    >
                      <Text
                        style={{
                          color: c.youtube_connected ? theme.success : theme.subtext,
                          fontSize: 11,
                          fontWeight: "800",
                        }}
                      >
                        {c.youtube_connected ? "● YT Linked" : "○ Not Linked"}
                      </Text>
                    </View>
                  </View>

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
                      {c.youtube_connected ? "Reconnect YouTube Channel" : "Connect YouTube Channel"}
                    </Text>
                  </TouchableOpacity>
                </View>
              ))}
            </>
          )}

          {tab === "api_keys" && (
            <View style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
              <View style={styles.apiTopRow}>
                <View style={{ flex: 1 }}>
                  <Text style={[styles.sectionTitle, { color: theme.text, marginBottom: 4 }]}>
                    Your AI & Voice Vault (BYOK)
                  </Text>
                  <Text style={[styles.muted, { color: theme.subtext, lineHeight: 18 }]}>
                    Plug in your own free-tier or pro AI keys — zero middleman markups, 100% your own quota & full creative control.
                  </Text>
                </View>
                <TouchableOpacity
                  style={[styles.refreshBtn, { backgroundColor: theme.chipBg, borderColor: theme.accent }]}
                  onPress={handleCheckLimits}
                  disabled={checkingLimits}
                >
                  <Ionicons name="pulse-outline" size={14} color={theme.accent} />
                  <Text style={{ color: theme.accent, fontSize: 11, fontWeight: "800", marginLeft: 4 }}>
                    {checkingLimits ? "Checking..." : "Check Quota"}
                  </Text>
                </TouchableOpacity>
              </View>

              {API_KEY_META.map((item) => {
                const status = apiKeyStatuses[item.field];
                const isShown = Boolean(visibleKeys[item.field]);
                const limit = status?.daily_limit || 0;
                const used = status?.used_today || 0;
                const remaining = status?.remaining_today ?? limit;
                const pct = limit > 0 ? Math.min(100, Math.round((remaining / limit) * 100)) : 0;

                return (
                  <View
                    key={item.field}
                    style={[styles.keyBlock, { backgroundColor: theme.surface, borderColor: theme.border }]}
                  >
                    <View style={styles.keyHeaderRow}>
                      <Text style={[styles.label, { color: theme.text, marginTop: 0, marginBottom: 2, flex: 1 }]}>
                        {item.label}
                      </Text>
                      <View style={styles.keyBadgeRow}>
                        {status?.configured ? (
                          <>
                            <View style={[styles.tierPill, { backgroundColor: theme.infoBg }]}>
                              <Text style={{ color: theme.accent, fontSize: 10, fontWeight: "800" }}>
                                {(status.plan_tier || "free").toUpperCase()}
                              </Text>
                            </View>
                            <Text style={{ color: theme.success, fontSize: 11, fontWeight: "800", marginLeft: 6 }}>
                              Saved ({status.masked})
                            </Text>
                            <TouchableOpacity onPress={() => handleClearKey(item.field)} style={{ marginLeft: 8 }}>
                              <Text style={{ color: theme.danger, fontSize: 11, fontWeight: "700" }}>Clear</Text>
                            </TouchableOpacity>
                          </>
                        ) : (
                          <Text style={{ color: theme.warn, fontSize: 11, fontWeight: "700" }}>Not Configured</Text>
                        )}
                      </View>
                    </View>

                    <Text style={{ color: theme.subtext, fontSize: 11, marginBottom: 7 }}>{item.hint}</Text>

                    <View
                      style={[
                        styles.fieldBox,
                        { backgroundColor: theme.bg, borderColor: borderFor(item.field), marginBottom: 6 },
                      ]}
                    >
                      <TextInput
                        style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                        placeholder={status?.configured ? `Replace (${status.masked})` : item.placeholder}
                        placeholderTextColor={theme.subtext}
                        secureTextEntry={!isShown}
                        autoCapitalize="none"
                        value={apiKeyInputs[item.field] || ""}
                        onChangeText={(val) => setApiKeyInputs((prev) => ({ ...prev, [item.field]: val }))}
                        onFocus={() => setFocusedField(item.field)}
                        onBlur={() => setFocusedField((f) => (f === item.field ? null : f))}
                      />
                      <TouchableOpacity
                        onPress={() => setVisibleKeys((prev) => ({ ...prev, [item.field]: !isShown }))}
                        style={[styles.eyeChip, { backgroundColor: theme.chipBg }]}
                      >
                        <Ionicons
                          name={isShown ? "eye-off-outline" : "eye-outline"}
                          size={15}
                          color={theme.accent}
                        />
                        <Text style={{ color: theme.accent, fontWeight: "800", fontSize: 11, marginLeft: 4 }}>
                          {isShown ? "Hide" : "Show"}
                        </Text>
                      </TouchableOpacity>
                    </View>

                    {item.hasQuota && status?.configured && limit > 0 && (
                      <View style={{ marginTop: 4 }}>
                        <View style={styles.quotaRow}>
                          <Text style={{ color: theme.subtext, fontSize: 11 }}>
                            Daily Quota: <Text style={{ color: theme.text, fontWeight: "800" }}>{remaining}</Text> / {limit} {status.unit} left ({used} used)
                          </Text>
                        </View>
                        <View style={[styles.progressTrack, { backgroundColor: theme.chipBg }]}>
                          <View
                            style={[
                              styles.progressFill,
                              {
                                width: `${pct}%` as any,
                                backgroundColor: pct > 25 ? theme.success : theme.danger,
                              },
                            ]}
                          />
                        </View>
                        {status.live_status ? (
                          <Text style={{ color: theme.accent, fontSize: 10, fontWeight: "700", marginTop: 4 }}>
                            {status.live_status}
                          </Text>
                        ) : null}
                      </View>
                    )}
                  </View>
                );
              })}

              <TouchableOpacity
                style={[styles.primaryBtn, { backgroundColor: theme.accent }]}
                onPress={handleSaveApiKeys}
                disabled={savingKeys}
              >
                <Text style={styles.primaryBtnText}>{savingKeys ? "Saving..." : "Save API Keys"}</Text>
              </TouchableOpacity>
            </View>
          )}

          {tab === "settings" && (
            <View style={[styles.card, { backgroundColor: theme.card, borderColor: theme.border }]}>
              <Text style={[styles.sectionTitle, { color: theme.text }]}>Settings & Play Store Compliance</Text>
              <Text style={[styles.label, { color: theme.subtext }]}>Backend Server URL</Text>
              <View
                style={[
                  styles.fieldBox,
                  { backgroundColor: theme.surface, borderColor: borderFor("settingsApiUrl") },
                ]}
              >
                <TextInput
                  style={[styles.fieldInput, NO_OUTLINE, { color: theme.text }]}
                  value={apiUrl}
                  onChangeText={async (val) => {
                    setApiUrl(val);
                    await setStoredItem(API_URL_KEY, val);
                  }}
                  onFocus={() => setFocusedField("settingsApiUrl")}
                  onBlur={() => setFocusedField((f) => (f === "settingsApiUrl" ? null : f))}
                  autoCapitalize="none"
                />
              </View>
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
          {(
            [
              { key: "studio", label: "STUDIO", icon: "film-outline" },
              { key: "channels", label: "CHANNELS", icon: "logo-youtube" },
              { key: "api_keys", label: "API KEYS", icon: "key-outline" },
              { key: "settings", label: "SETTINGS", icon: "settings-outline" },
            ] as const
          ).map((item) => {
            const active = tab === item.key;
            return (
              <TouchableOpacity key={item.key} style={styles.navItem} onPress={() => setTab(item.key)}>
                <Ionicons name={item.icon} size={18} color={active ? theme.accent : theme.subtext} />
                <Text style={[styles.navText, { color: active ? theme.accent : theme.subtext, marginTop: 3 }]}>
                  {item.label}
                </Text>
              </TouchableOpacity>
            );
          })}
        </View>

        <Modal visible={previewJob !== null} animationType="slide" onRequestClose={() => setPreviewJob(null)}>
          <SafeAreaView style={[styles.container, { backgroundColor: theme.bg }]}>
            <View style={[styles.header, { borderBottomColor: theme.border, backgroundColor: theme.surface }]}>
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

        <TimePickerModal
          visible={timePickerVisible}
          value24={newTime}
          theme={theme}
          onCancel={() => setTimePickerVisible(false)}
          onConfirm={(picked) => {
            setNewTime(picked);
            setTimePickerVisible(false);
          }}
        />
      </SafeAreaView>
    </ImageBackground>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  centerScreen: { flex: 1, alignItems: "center", justifyContent: "center" },
  authWrap: { flexGrow: 1, justifyContent: "center", padding: 20, maxWidth: 500, width: "100%", alignSelf: "center" },
  authTopBar: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 16 },
  liveBadge: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1.5 },
  liveBadgeText: { fontSize: 11, fontWeight: "800", letterSpacing: 0.5 },
  themeBtn: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: 999, borderWidth: 1.5 },
  themeBtnText: { fontSize: 12, fontWeight: "700" },
  heroBlock: { alignItems: "center", marginBottom: 20 },
  brandTitle: { fontSize: 36, fontWeight: "900", letterSpacing: -1, textAlign: "center" },
  brandSub: { fontSize: 14, textAlign: "center", marginTop: 6, lineHeight: 20, paddingHorizontal: 8 },
  stickerRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 8, marginTop: 10 },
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
  infoBanner: {
    flexDirection: "row",
    alignItems: "center",
    borderRadius: 14,
    padding: 14,
    marginBottom: 14,
    borderWidth: 1.5,
  },
  tabRow: { flexDirection: "row", borderRadius: 12, padding: 4, marginBottom: 14, borderWidth: 1 },
  tabPill: { flex: 1, paddingVertical: 9, alignItems: "center", borderRadius: 9 },
  tabPillText: { fontWeight: "800", fontSize: 13 },
  sectionTitle: { fontSize: 16, fontWeight: "800", marginBottom: 10 },
  label: { fontSize: 12, fontWeight: "700", marginBottom: 6, marginTop: 6 },
  fieldBox: {
    flexDirection: "row",
    alignItems: "center",
    borderRadius: 12,
    borderWidth: 1.5,
    paddingHorizontal: 12,
    marginBottom: 8,
  },
  fieldInput: {
    flex: 1,
    paddingVertical: 11,
    fontSize: 14,
  },
  inputIcon: { marginRight: 8 },
  eyeChip: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
    marginLeft: 6,
  },
  fieldError: { fontSize: 12, fontWeight: "600", marginBottom: 6 },
  infoLabelRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  infoBadge: { padding: 4, borderRadius: 999, borderWidth: 1 },
  tooltipBox: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 10, borderWidth: 1, marginBottom: 10 },
  errorBanner: { padding: 10, borderRadius: 10, borderWidth: 1, marginBottom: 10 },
  rowWrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 10 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 20, marginRight: 6 },
  miniChip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999 },
  chipText: { fontSize: 12, fontWeight: "700" },
  slotGrid: { flexDirection: "row", gap: 10, marginBottom: 10 },
  slotCard: { flex: 1, borderRadius: 12, borderWidth: 1.5, padding: 12 },
  slotTop: { flexDirection: "row", alignItems: "center" },
  switchRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginVertical: 8 },
  primaryBtn: { borderRadius: 12, paddingVertical: 13, alignItems: "center", marginTop: 6 },
  primaryBtnText: { color: "#FFFFFF", fontWeight: "800", fontSize: 14 },
  secondaryBtn: { borderRadius: 12, paddingVertical: 10, alignItems: "center", marginTop: 10 },
  secondaryBtnText: { fontWeight: "700", fontSize: 13 },
  dangerBtn: { borderRadius: 12, paddingVertical: 12, alignItems: "center", marginTop: 16 },
  channelCardTop: { flexDirection: "row", alignItems: "flex-start", justifyContent: "space-between", gap: 10 },
  statusPill: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999 },
  apiTopRow: { flexDirection: "row", alignItems: "flex-start", gap: 10, marginBottom: 14 },
  refreshBtn: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: 10,
    borderWidth: 1,
  },
  keyBlock: { borderRadius: 12, borderWidth: 1, padding: 12, marginBottom: 12 },
  keyHeaderRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  keyBadgeRow: { flexDirection: "row", alignItems: "center" },
  tierPill: { paddingHorizontal: 7, paddingVertical: 2, borderRadius: 6 },
  quotaRow: { flexDirection: "row", justifyContent: "space-between", marginBottom: 4 },
  progressTrack: { height: 6, borderRadius: 999, overflow: "hidden" },
  progressFill: { height: 6, borderRadius: 999 },
  jobTitle: { fontWeight: "800", fontSize: 14, marginBottom: 4 },
  muted: { fontSize: 12 },
  errorText: { fontSize: 12, marginTop: 6 },
  navbar: { flexDirection: "row", borderTopWidth: 1 },
  navItem: { flex: 1, paddingVertical: 10, alignItems: "center" },
  navText: { fontSize: 11, fontWeight: "800" },
});
