variable "tenancy_ocid" {
  type        = string
  description = "OCI Tenancy OCID (Profile -> Tenancy -> OCID)."
}

variable "compartment_ocid" {
  type        = string
  default     = null
  description = "Target Compartment OCID. Defaults to root tenancy_ocid when null."
}

variable "region" {
  type        = string
  default     = "ap-mumbai-1"
  description = "OCI Home Region (Always Free Compute must live in your home region)."
}

variable "auth_mode" {
  type        = string
  default     = "InstancePrincipal"
  description = "Use 'InstancePrincipal' inside OCI Cloud Shell, or 'APIKey' when running locally with ~/.oci/config."

  validation {
    condition     = contains(["InstancePrincipal", "APIKey", "SecurityToken"], var.auth_mode)
    error_message = "auth_mode must be InstancePrincipal, APIKey, or SecurityToken."
  }
}

variable "user_ocid" {
  type        = string
  default     = null
  description = "Optional User OCID (leave null when using InstancePrincipal in Cloud Shell or ~/.oci/config)."
}

variable "fingerprint" {
  type        = string
  default     = null
  description = "Optional API key fingerprint (leave null when using InstancePrincipal or ~/.oci/config)."
}

variable "private_key_path" {
  type        = string
  default     = null
  description = "Optional path to OCI API signing private PEM key (leave null in Cloud Shell)."
}

variable "config_file_profile" {
  type        = string
  default     = null
  description = "Optional ~/.oci/config profile name when auth_mode = APIKey (e.g. DEFAULT)."
}

variable "ssh_public_key" {
  type        = string
  description = "Public SSH key line (ssh-ed25519 ... or ssh-rsa ...) for the 'ubuntu' user."
}

variable "ssh_allowed_cidr" {
  type        = string
  default     = "0.0.0.0/0"
  description = "CIDR allowed to SSH on port 22 (narrow to <your-ip>/32 for stricter security)."
}

variable "availability_domain_index" {
  type        = number
  default     = 0
  description = "AD index within region (ap-mumbai-1 has 1 AD, index 0)."
}

variable "instance_shape" {
  type        = string
  default     = "VM.Standard.A1.Flex"
  description = "Always Free Ampere ARM64 shape."
}

variable "ocpus" {
  type        = number
  default     = 2
  description = "OCPUs (current Always Free Ampere A1 pool limit is 2 OCPUs total)."

  validation {
    condition     = var.ocpus >= 1 && var.ocpus <= 2
    error_message = "Keep ocpus between 1 and 2 to stay within Always Free A1 limits."
  }
}

variable "memory_in_gbs" {
  type        = number
  default     = 12
  description = "Memory GB (current Always Free Ampere A1 pool limit is 12 GB total)."

  validation {
    condition     = var.memory_in_gbs >= 1 && var.memory_in_gbs <= 12
    error_message = "Keep memory_in_gbs between 1 and 12 to stay within Always Free A1 limits."
  }
}

variable "boot_volume_gb" {
  type        = number
  default     = 100
  description = "Boot volume GB (50..200; 100 GB leaves 100 GB Always Free storage if adding 2x E2.1.Micro later)."

  validation {
    condition     = var.boot_volume_gb >= 50 && var.boot_volume_gb <= 200
    error_message = "Keep boot_volume_gb between 50 and 200 to stay within Always Free 200 GB storage limit."
  }
}

variable "name_prefix" {
  type        = string
  default     = "shorts"
  description = "Prefix applied to OCI VCN, subnet, and instance display names."
}

variable "repo_url" {
  type        = string
  default     = "https://github.com/vv2002may/shorts-pipeline.git"
  description = "Git URL to clone or configure on the VM (private repos use SSH deploy key post-boot)."
}

variable "channel_id" {
  type        = string
  default     = "trendinshortsdaily"
  description = "Default YouTube channel ID for the systemd timer."
}
