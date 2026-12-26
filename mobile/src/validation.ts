export type PasswordCheck = {
  minLength: boolean;
  hasUpper: boolean;
  hasLower: boolean;
  hasSpecial: boolean;
  noEdgeSpaces: boolean;
};

export function validateEmail(raw: string): string | null {
  const value = raw.trim();
  if (!value) return "Email is required.";
  if (/\s/.test(raw)) return "Email cannot contain spaces.";
  if (value.includes("..")) return "Email cannot contain consecutive dots.";
  const emailRegex = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
  if (!emailRegex.test(value)) {
    return "Enter a valid email (e.g. name@gmail.com).";
  }
  return null;
}

export function checkPasswordRules(password: string): PasswordCheck {
  return {
    minLength: password.length >= 8,
    hasUpper: /[A-Z]/.test(password),
    hasLower: /[a-z]/.test(password),
    hasSpecial: /[^A-Za-z0-9\s]/.test(password),
    noEdgeSpaces: password.length > 0 && password === password.trim(),
  };
}

export function validatePassword(password: string): string | null {
  if (!password) return "Password is required.";
  const checks = checkPasswordRules(password);
  if (!checks.noEdgeSpaces) return "No leading or trailing spaces allowed.";
  if (!checks.minLength) return "Password must be at least 8 characters.";
  if (!checks.hasUpper) return "Include at least one uppercase letter (A-Z).";
  if (!checks.hasLower) return "Include at least one lowercase letter (a-z).";
  if (!checks.hasSpecial) return "Include at least one special character (!@#$...).";
  return null;
}
