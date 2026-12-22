terraform {
  required_version = ">= 1.3.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 5.0.0"
    }
  }
}

provider "oci" {
  auth                = var.auth_mode
  region              = var.region
  tenancy_ocid        = var.tenancy_ocid
  user_ocid           = var.user_ocid
  fingerprint         = var.fingerprint
  private_key_path    = var.private_key_path
  config_file_profile = var.config_file_profile
}

data "oci_identity_availability_domains" "ads" {
  compartment_id = var.tenancy_ocid
}

data "oci_core_images" "ubuntu_24_04_arm" {
  compartment_id           = local.effective_compartment_id
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "24.04"
  shape                    = var.instance_shape
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

locals {
  effective_compartment_id = coalesce(var.compartment_ocid, var.tenancy_ocid)
  resolved_ad_name         = data.oci_identity_availability_domains.ads.availability_domains[var.availability_domain_index].name
}

resource "oci_core_vcn" "shorts_vcn" {
  compartment_id = local.effective_compartment_id
  cidr_block     = "10.0.0.0/16"
  display_name   = "${var.name_prefix}-vcn"
  dns_label      = "shortsvcn"
}

resource "oci_core_internet_gateway" "shorts_igw" {
  compartment_id = local.effective_compartment_id
  vcn_id         = oci_core_vcn.shorts_vcn.id
  display_name   = "${var.name_prefix}-igw"
  enabled        = true
}

resource "oci_core_route_table" "shorts_rt" {
  compartment_id = local.effective_compartment_id
  vcn_id         = oci_core_vcn.shorts_vcn.id
  display_name   = "${var.name_prefix}-public-rt"

  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.shorts_igw.id
  }
}

resource "oci_core_security_list" "shorts_sec" {
  compartment_id = local.effective_compartment_id
  vcn_id         = oci_core_vcn.shorts_vcn.id
  display_name   = "${var.name_prefix}-ssh-sec"

  egress_security_rules {
    destination = "0.0.0.0/0"
    protocol    = "all"
    stateless   = false
  }

  ingress_security_rules {
    protocol    = "6" # TCP
    source      = var.ssh_allowed_cidr
    stateless   = false
    description = "SSH access"
    tcp_options {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_subnet" "shorts_subnet" {
  compartment_id             = local.effective_compartment_id
  vcn_id                     = oci_core_vcn.shorts_vcn.id
  cidr_block                 = "10.0.1.0/24"
  display_name               = "${var.name_prefix}-public-subnet"
  dns_label                  = "shortspub"
  route_table_id             = oci_core_route_table.shorts_rt.id
  security_list_ids          = [oci_core_security_list.shorts_sec.id]
  prohibit_public_ip_on_vnic = false
}

resource "oci_core_instance" "shorts_runner" {
  compartment_id      = local.effective_compartment_id
  availability_domain = local.resolved_ad_name
  display_name        = "${var.name_prefix}-arm-vm"
  shape               = var.instance_shape

  shape_config {
    ocpus         = var.ocpus
    memory_in_gbs = var.memory_in_gbs
  }

  source_details {
    source_type             = "image"
    source_id               = data.oci_core_images.ubuntu_24_04_arm.images[0].id
    boot_volume_size_in_gbs = var.boot_volume_gb
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.shorts_subnet.id
    assign_public_ip = true
    display_name     = "${var.name_prefix}-vnic"
  }

  metadata = {
    ssh_authorized_keys = trimspace(var.ssh_public_key)
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml", {
      repo_url   = var.repo_url
      channel_id = var.channel_id
    }))
  }

  freeform_tags = {
    ManagedBy = "terraform"
    Project   = "shorts-pipeline"
    Tier      = "AlwaysFree"
  }
}
