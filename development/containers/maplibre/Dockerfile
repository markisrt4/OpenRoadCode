# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

ARG BASE_IMAGE=debian:trixie
FROM ${BASE_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y \
    build-essential \
    clang \
    clang-tidy \
    cmake \
    ccache \
    ninja-build \
    pkg-config \
    git \
    curl \
    libcurl4-openssl-dev \
    libglfw3-dev \
    libuv1-dev \
    libpng-dev \
    libicu-dev \
    libjpeg-dev \
    libwebp-dev \
    libegl1-mesa-dev \
    libgl1-mesa-dev \
    libboost-all-dev \
    liblua5.4-dev \
    libsqlite3-dev \
    rapidjson-dev \
    libspdlog-dev \
    libshp-dev \
    xvfb \
    vim \
    libzmq3-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
