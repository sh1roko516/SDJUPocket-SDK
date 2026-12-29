package com.sh1roko.sdjupocket.data.map

import kotlin.math.hypot

data class MapPoint(val x: Float, val y: Float)

data class CampusBounds(val left: Float, val top: Float, val right: Float, val bottom: Float) {
    val width: Float get() = right - left
    val height: Float get() = bottom - top
    val center: MapPoint get() = MapPoint((left + right) / 2, (top + bottom) / 2)

    fun distanceTo(point: MapPoint): Float = hypot(
        point.x - point.x.coerceIn(left, right),
        point.y - point.y.coerceIn(top, bottom),
    )
}

enum class MapLayer(val filled: Boolean) {
    Grounds(true), Green(true), Water(true), Plaza(true), Parking(true), Track(true), Field(true),
    Steps(true), ParkingStall(true), Road(false), Path(false), Crossing(false), Building(true),
}

data class CampusShape(val layer: MapLayer, val lines: List<List<MapPoint>>)
data class CampusLabel(val title: String, val position: MapPoint, val important: Boolean, val road: Boolean = false)
enum class CampusPlaceKind { Food, Parking, Sport, Parcel, Market, Landmark, Service, Books }
data class CampusPlace(val title: String, val position: MapPoint, val kind: CampusPlaceKind)
data class CampusPlaceLayer(val places: List<CampusPlace>, val savedOffline: Boolean)
data class CampusMap(
    val bounds: CampusBounds,
    val shapes: List<CampusShape>,
    val labels: List<CampusLabel>,
    val trees: List<MapPoint>,
)
data class CampusMapResult(val map: CampusMap, val savedOffline: Boolean)
