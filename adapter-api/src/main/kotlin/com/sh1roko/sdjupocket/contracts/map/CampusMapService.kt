package com.sh1roko.sdjupocket.contracts.map

import com.sh1roko.sdjupocket.data.map.CampusMap
import com.sh1roko.sdjupocket.data.map.CampusMapResult
import com.sh1roko.sdjupocket.data.map.CampusPlace
import com.sh1roko.sdjupocket.data.map.CampusPlaceLayer

/** Identifies a public campus, never the position of a device. */
interface MapCampus {
    val mapId: Int
}

enum class MapResource(val byteLimit: Int) {
    Base(8 * 1024 * 1024),
    Places(512 * 1024),
}

/** Download returns the same format consumed by the cache decoder. Format errors are IOExceptions. */
interface CampusMapSource {
    suspend fun download(campus: MapCampus, resource: MapResource): ByteArray
    fun decodeMap(campus: MapCampus, bytes: ByteArray): CampusMap
    fun decodePlaces(campus: MapCampus, bytes: ByteArray): List<CampusPlace>
}

/** File operations are serialized by the host, including transitions between logins. */
interface CampusMapCache {
    fun read(campus: MapCampus, resource: MapResource): ByteArray
    fun write(campus: MapCampus, resource: MapResource, bytes: ByteArray)
}

interface CampusMapService {
    suspend fun load(campus: MapCampus): CampusMapResult
    /** A missing or offline optional layer must not invalidate the base map. */
    suspend fun loadPlaces(campus: MapCampus): CampusPlaceLayer?
}
